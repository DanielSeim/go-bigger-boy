#include "gameboy/sgb_audio_mixer.hpp"

#include <algorithm>
#include <limits>
#include <stdexcept>

namespace gameboy {
SgbAudioMixer::SgbAudioMixer(unsigned hz, unsigned gb, unsigned snes, SnesVideoRegion region)
    : output_hz_(hz), gb_gain_q15_(gb), snes_gain_q15_(snes), master_hz_(snes_master_hz(region)) {
    if (hz < 8000 || hz > 48000 || gb > 32768 || snes > 32768)
        throw std::invalid_argument("invalid SGB audio rate or Q15 gain");
    maximum_sample_clock_ = std::numeric_limits<std::uint64_t>::max() / output_hz_;
    maximum_advance_clock_ = (std::numeric_limits<std::uint64_t>::max() - master_hz_) / output_hz_;
}
bool SgbAudioMixer::push(Source source, std::uint64_t clock, StereoSample sample) noexcept {
    const auto index = static_cast<unsigned>(source);
    if (index >= streams_.size() || clock > maximum_sample_clock_ ||
        clock*output_hz_ < time_) return false;
    auto& s = streams_[index];
    if (s.count == capacity || clock < s.last_clock) return false;
    s.events[(s.head+s.count)%capacity] = {clock,sample};
    ++s.count; s.last_clock = clock;
    next_event_ = std::min(next_event_,clock*output_hz_);
    return true;
}
bool SgbAudioMixer::reset_gb_at(std::uint64_t clock) noexcept {
    if (clock > maximum_sample_clock_ ||
        clock*output_hz_ < time_) return false;
    auto& s = streams_[0];
    auto count = s.count;
    while (count && s.events[(s.head+count-1)%capacity].clock >= clock) --count;
    if (count == capacity) return false;
    while (s.count > count) { s.events[(s.head+--s.count)%capacity] = {}; }
    s.last_clock = clock;
    refresh_cache();
    return push(Source::gb, clock, {});
}
bool SgbAudioMixer::set_amplifier_mute(std::uint64_t clock, bool muted) noexcept {
    if (clock > maximum_sample_clock_ || clock * output_hz_ < time_ ||
        clock < amplifier_.last_clock) return false;
    const auto tail = (amplifier_.head + amplifier_.count + capacity - 1) % capacity;
    const auto held = amplifier_.count ? amplifier_.events[tail].sample : amplifier_.held;
    if (held.left == muted) {
        amplifier_.last_clock = clock;
        return true;
    }
    if (amplifier_.count == capacity) return false;
    amplifier_.events[(amplifier_.head + amplifier_.count) % capacity] =
        {clock, {static_cast<std::int16_t>(muted), 0}};
    ++amplifier_.count;
    amplifier_.last_clock = clock;
    next_event_ = std::min(next_event_, clock * output_hz_);
    return true;
}
void SgbAudioMixer::refresh_cache() noexcept {
    next_event_ = std::numeric_limits<std::uint64_t>::max();
    for (const auto& s:streams_)
        if (s.count) next_event_ = std::min(next_event_,s.events[s.head].clock*output_hz_);
    if (amplifier_.count)
        next_event_ = std::min(next_event_, amplifier_.events[amplifier_.head].clock * output_hz_);
    if (amplifier_.held.left) {
        left_level_ = right_level_ = 0;
        return;
    }
    left_level_ = std::int64_t(streams_[0].held.left)*gb_gain_q15_ +
                  std::int64_t(streams_[1].held.left)*snes_gain_q15_;
    right_level_ = std::int64_t(streams_[0].held.right)*gb_gain_q15_ +
                   std::int64_t(streams_[1].held.right)*snes_gain_q15_;
}
bool SgbAudioMixer::advance_to(std::uint64_t clock) noexcept {
    if (clock > maximum_advance_clock_) return false;
    const auto target = clock*output_hz_;
    if (target < time_) return false;
    if (target < (produced_+1)*master_hz_ && target < next_event_) {
        const auto duration = static_cast<std::int64_t>(target-time_);
        left_area_ += left_level_*duration; right_area_ += right_level_*duration;
        time_ = target; return true;
    }
    if (target/master_hz_-produced_ > capacity-count_) return false;
    const auto consume = [&](Stream& stream) {
        bool changed = false;
        while (stream.count && stream.events[stream.head].clock * output_hz_ <= time_) {
            stream.held = stream.events[stream.head].sample;
            stream.events[stream.head] = {};
            stream.head = (stream.head + 1) % capacity;
            --stream.count;
            changed = true;
        }
        return changed;
    };
    const auto apply_events = [&] {
        const auto gb_changed = consume(streams_[0]);
        const auto snes_changed = consume(streams_[1]);
        const auto amplifier_changed = consume(amplifier_);
        if (gb_changed || snes_changed || amplifier_changed) refresh_cache();
    };
    while (time_ < target) {
        // Apply all changes at this time, including equal-timestamp reset/data.
        apply_events();
        const auto boundary = (produced_+1)*master_hz_;
        auto end = std::min(target,boundary);
        end = std::min(end,next_event_);
        const auto duration = static_cast<std::int64_t>(end-time_);
        left_area_ += left_level_*duration; right_area_ += right_level_*duration;
        time_ = end;
        if (end == boundary) {
            const auto divisor = std::int64_t(master_hz_)*32768;
            const auto round = [divisor](std::int64_t value) {
                return value < 0 ? -((-value+divisor/2)/divisor) : (value+divisor/2)/divisor;
            };
            const auto l = round(left_area_), r = round(right_area_);
            if (l < -32768 || l > 32767 || r < -32768 || r > 32767) ++clipped_;
            pcm_[(head_+count_)%capacity] = {
                static_cast<std::int16_t>(std::clamp<std::int64_t>(l,-32768,32767)),
                static_cast<std::int16_t>(std::clamp<std::int64_t>(r,-32768,32767))};
            ++count_; ++produced_; left_area_ = right_area_ = 0;
        }
    }
    // Consume events exactly on the target, before the next output interval.
    apply_events();
    return true;
}
bool SgbAudioMixer::pop_sample(StereoSample& sample) noexcept {
    if (!count_) return false;
    sample = pcm_[head_]; pcm_[head_] = {};
    head_ = (head_+1)%capacity; --count_; return true;
}
bool SgbAudioMixer::validate() const noexcept {
    if (output_hz_ < 8000 || output_hz_ > 48000 || gb_gain_q15_ > 32768 || snes_gain_q15_ > 32768 ||
        head_ >= capacity || count_ > capacity || produced_ < count_ || clipped_ > produced_ ||
        produced_ != time_/master_hz_) return false;
    const auto area_bound = std::int64_t(time_%master_hz_)*32768*(gb_gain_q15_+snes_gain_q15_);
    if (left_area_ < -area_bound || left_area_ > area_bound ||
        right_area_ < -area_bound || right_area_ > area_bound) return false;
    for (const auto* source : {&streams_[0], &streams_[1], &amplifier_}) {
        const auto& s = *source;
        if (s.head >= capacity || s.count > capacity ||
            s.last_clock > std::numeric_limits<std::uint64_t>::max()/output_hz_) return false;
        auto previous = time_/output_hz_;
        for (std::size_t n=0;n<s.count;++n) {
            const auto clock = s.events[(s.head+n)%capacity].clock;
            if (clock < previous || clock > s.last_clock || clock*output_hz_ <= time_) return false;
            const auto& sample = s.events[(s.head + n) % capacity].sample;
            if (source == &amplifier_ && ((sample.left != 0 && sample.left != 1) || sample.right))
                return false;
            previous = clock;
        }
    }
    return (amplifier_.held.left == 0 || amplifier_.held.left == 1) && amplifier_.held.right == 0;
}
} // namespace gameboy
