#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an opt-in single-channel vendor-format music experiment with owned assets."""
import argparse
import hashlib
import re
from pathlib import Path
from build_sgb_prototype import assemble, ROOT


def long_branches(source):
    """Keep independently authored guard paths independent of branch distances."""
    sequence = 0
    def expand(match):
        nonlocal sequence
        sequence += 1
        inverse = {'beq': 'bne', 'bne': 'beq', 'bcc': 'bcs', 'bcs': 'bcc'}[match[1]]
        label = f'vendor_guard_{sequence}'
        return f'    {inverse} {label}\n    jmp {match[2]}\n{label}:\n'
    return re.sub(r'    (beq|bne|bcc|bcs) (vendor_[a-z_]+)\n', expand, source)


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError('vendor host hook changed: ' + old)
    return source.replace(old, new)


def portable_velocity():
    # Constraints from authored velocity sweeps with different song and
    # channel volumes give one coefficient per nonzero velocity.
    return (0, 50, 76, 101, 114, 127, 140, 152, 165, 178, 191, 203, 216, 229, 242, 252)


def portable_pan():
    # Both channels traverse the same curve in opposite directions.
    # These coefficients reproduce authored sweeps at five gain levels.
    return (0, 0, 3, 7, 13, 21, 30, 41, 52, 66, 81, 94, 103, 110, 115, 119, 122, 124, 125, 126, 127)


def pack_effect_descriptors(presets, voices):
    """Keep the original authored effect settings in two bytes per sound."""
    def values(source, label):
        body = re.search(rf'^{label}:\n((?:    \.byte [^\n]+\n)+)', source, re.M)[1]
        return [int(value, 16) for value in re.findall(r'\$([0-9a-f]{2})', body, re.I)]

    fields = []
    for channel, routes, count, opening in (
            ('a', (0, 0x80, 0xc0, 0), 49, [0, 1, 2, 3, 3, 1]),
            ('b', (0x20, 0x30, 0x32, 0x33), 26, [0, 1, 2, 3, 3, 0])):
        samples, pitches, gains = (values(presets, f'{channel}_{field}')
                                  for field in ('samples', 'pitches', 'gains'))
        masks = values(voices, f'vendor_effect_{channel}_masks')
        if any(len(entries) != count for entries in (samples, pitches, gains, masks)):
            raise ValueError(f'wrong number of group {channel} effect presets')
        samples[:6] = opening
        for sample, pitch, gain, mask in zip(samples, pitches, gains, masks, strict=True):
            if sample > 3 or gain & 3:
                raise ValueError('effect sample or gain cannot be packed')
            # Group B's zero slot is never selected by the command handler.
            if channel == 'b' and mask == 0 and sample == 0 and pitch == 0 and gain == 0:
                mask = 0x20
            fields += [(sample << 6) | (pitch & 0x3f), gain | routes.index(mask)]
    pitch = ','.join(f'${value:02x}' for value in fields[::2])
    gain = ','.join(f'${value:02x}' for value in fields[1::2])
    return f'.byte {pitch}\nvendor_effect_gain_routes:\n.byte {gain}\n'


def build_payload(*, selection_wait=False, portable=False):
    """Return one legacy program, or the two IPL blocks for the portable host."""
    if type(selection_wait) is not bool:
        raise ValueError('selection_wait must be boolean')
    source = (ROOT / 'firmware/sgb/vendor_music.asm').read_text()
    if selection_wait:
        source = replace(source, 'vendor_cold:\n', 'vendor_cold:\n    mov $7b, #$00\n    mov $7c, #$00\n')
        source = replace(source, 'vendor_restart:\n', 'vendor_restart:\n    mov $7b, #$00\n    mov $7c, #$00\n')
        source = replace(source, 'vendor_prepare:\n', 'vendor_prepare:\n    mov $7c, #$00\n')
        for label in ('vendor_stop', 'vendor_loader', 'vendor_bad'):
            source = replace(source, label+':\n', label+':\n    mov $7b, #$00\n    mov $7c, #$00\n')
        source = replace(source, '    call vendor_word\n    mov a, $43\n    mov $20, a\n',
            '    call vendor_word\n    call vendor_selection_wait\n    mov a, $43\n    mov $20, a\n')
        source = replace(source, '    mov $32, a\n    jmp vendor_track\n',
            '    mov $32, a\n    mov a, $3d\n    beq vendor_selection_tempo_done\n    mov a, $32\n    mov $7b, a\nvendor_selection_tempo_done:\n    jmp vendor_track\n')
        source = replace(source, 'vendor_measured_pitch:\n',
            (ROOT / 'firmware/sgb/vendor_selection_wait.asm').read_text()+'\nvendor_measured_pitch:\n')
    source = replace(source, '    mov x, #$00\n', '    .byte $cd, $00\n')
    pitches = [min(16383, round(1068 * 2 ** ((note - 24) / 12))) for note in range(72)]
    # Limited register observations from owned note fixtures, not a resident
    # table extraction or a pitch law outside these fourteen notes.
    measured = (1068,1132,1200,1272,1348,1428,1512,1604,1700,1800,1908,2020,2140,2268)
    source = replace(source, 'vendor_measured_pitch:\n', 'vendor_measured_pitch:\n.byte ' +
        ','.join(f'${byte:02x}' for pitch in measured for byte in pitch.to_bytes(2,'little')) + '\n')
    source += '.byte ' + ','.join(f'${byte:02x}' for pitch in pitches for byte in pitch.to_bytes(2, 'little')) + '\n'
    if portable:
        effects = ROOT / 'firmware/sgb/portable'
        pitch_start = source.index('vendor_tuned_pitch:\n')
        pitch_end = source.index('; Calibrated owned-fixture profiles', pitch_start)
        source = source[:pitch_start] + (effects / 'vendor_tuned_pitch.asm').read_text() + '\n' + source[pitch_end:]
        # Portable gates and event boundaries run exclusively on the score
        # clock. Keep the fixture-calibrated player in the diagnostic build.
        gate_profiles = source.index('vendor_gate_lookup:\n')
        release = source.index('vendor_release:\n', gate_profiles)
        source = source[:gate_profiles] + source[release:]
        gate_profiles = source.index('vendor_gate_profiles:\n')
        measured_volume = source.index('vendor_measured_volume:\n', gate_profiles)
        source = source[:gate_profiles] + source[measured_volume:]
        # A word counter consumes one bounded score read per byte. YA and
        # the caller's X index can be used without saving any parser fields.
        source = replace(source, '    mov a, $28\n    or a, $29\n    beq vendor_bad\n'
                         '    mov a, $28\n    bne vendor_budget_low\n    dec $29\n'
                         'vendor_budget_low:\n    dec $28\n',
                         '    .byte $ba,$28\n    beq vendor_bad\n    .byte $1a,$28\n')
        source = replace(source, '    mov $4a, a\n    inc $20\n    mov a, $20\n'
                         '    bne vendor_read_return\n    inc $21\nvendor_read_return:\n    mov a, $4a\n',
                         '    .byte $3a,$20\n    or a, #$00\n')
        # Compare the complete pointer against the exclusive limit. This
        # removes separate high-byte and low-byte branches at each read.
        source = replace(source, '    mov a, $21\n    cmp a, #$2b\n    bcc vendor_bad\n'
                         '    cmp a, $27\n    bcc vendor_read_ok\n    bne vendor_bad\n'
                         '    mov a, $20\n    cmp a, $26\n    bcs vendor_bad\nvendor_read_ok:\n',
                         '    mov a, $21\n    cmp a, #$2b\n    bcc vendor_bad\n'
                         '    .byte $ba,$20,$5a,$26  ; MOVW YA,$20 / CMPW YA,$26\n'
                         '    bcs vendor_bad\n')
        # Check both bytes of a table word at once. The second byte can
        # cross a page but must still lie inside the admitted score.
        source = replace(source, 'vendor_word:\n    call vendor_read\n    mov $43, a\n'
                         '    call vendor_read\n    mov $44, a\n    ret\n',
                         'vendor_word:\n    jmp vendor_read_word\n')
        source = replace(source, 'vendor_service:\n    mov a, $f4\n',
            'vendor_service:\n    call vendor_effect_clock\nvendor_service_ports:\n    mov a, $f4\n')
        source = replace(source, '    mov $d0, a\n    mov a, $f7\n',
            '    mov $d0, a\n    cmp a, #$fe\n    beq vendor_loader\n    mov a, $f7\n'
            '    cmp a, #$04\n    bne local_vendor_command\n    jmp vendor_amplifier_mute\n'
            'local_vendor_command:\n')
        source = replace(source, '    mov a, $f5\n    or a, $f6\n    bne vendor_bad\n',
            '    call vendor_effects\n')
        source = replace(source, 'vendor_stage:\n', 'vendor_stage:\n    mov a, $f5\n    mov $86, a\n')
        stage_volume = source.index('    mov $df, #$7f\n', source.index('vendor_stage:\n'))
        stage_volume_end = source.index('    mov a, $f6\n', stage_volume)
        source = source[:stage_volume] + '    call vendor_fade_target\n' + source[stage_volume_end:]
        source = replace(source, '    cmp a, #$80\n    beq vendor_stop\n    cmp a, #$04\n',
                         '    cmp a, #$80\n    beq vendor_stage_stop\n    cmp a, #$10\n')
        source = replace(source, '    mov $d1, a\nvendor_ack:\n',
                         '    mov $d1, a\n    bra vendor_ack\nvendor_stage_stop:\n'
                         '    mov a, $d0\n    mov $f4, a\n    jmp vendor_stop_music\nvendor_ack:\n')
        source = replace(source, 'vendor_restart:\n',
                         'vendor_restart:\n    call vendor_install_owned_samples\n')
        source = replace(source, 'vendor_bad_poll:\n    bra vendor_bad_poll\n',
            'vendor_bad_poll:\n    jmp vendor_poll\n')
        source = replace(source, 'vendor_bad:\n    call vendor_mute\n',
                         'vendor_bad:\n    call vendor_release\n    mov $d1, #$00\n')
        source = replace(source, 'vendor_prepare:\n    call vendor_mute\n',
                         'vendor_prepare:\n    call vendor_release\n    mov $5E, #$00\n    mov $15, #$00\n')
        source = replace(source, '    mov $3d, #$00\n    call vendor_song\n',
                         '    mov $B3, #$00\n    mov $3d, #$00\nvendor_validate_score:\n    call vendor_song\n')
        source = replace(source, '    call vendor_song\n    call vendor_release\n',
                         '    call vendor_song\n    call vendor_complete_pattern_score\n')
        source = replace(source, '    mov a, $0508\n    mov $df, a\n',
                         '    call vendor_restore_gain\n')
        source = replace(source, '    .byte $c5, $08, $05\n',
                         '    .byte $c5, $7e, $4f\n    call vendor_save_gain\n')
        echo_start = source.index('vendor_echo_apply:\n')
        echo_filter = source.index('    mov a, $3c\n', echo_start)
        source = (source[:echo_start] + 'vendor_queue_echo_feedback:\n'
                  + '    .byte $02,$EC              ; SET1 $EC.0: pending feedback.\n'
                  + 'vendor_echo_write_filter:\n' + source[echo_filter:])
        source = replace(source, 'vendor_setup:\n',
                         'vendor_setup:\n    call vendor_reset_echo_runtime\n'
                         '    mov $f2, #$6C\n    mov a, #$20\n    call vendor_write_flg\n')
        source = replace(source, 'vendor_cold:\n    mov $d2, #$00\n',
                         'vendor_cold:\n    call vendor_reset_amplifier\n')
        source = replace(source, '    mov $f2, #$6c\n    mov $f3, #$e0\n',
                         '    jmp vendor_reset_dsp\n')
        source = replace(source, '    jmp vendor_reset_dsp\n    ret\nvendor_bad:',
                         '    jmp vendor_reset_dsp\nvendor_bad:')
        source = replace(source, '    mov $f2, #$6c\n    mov $f3, #$00\n    mov $fa, #$10\n',
                         '    mov $fa, #$10\n')
        source = replace(source, 'vendor_release:\n    mov $f1, #$80\n    mov $f2, #$4c\n'
                         '    mov $f3, #$00\n    mov $f2, #$5c\n    mov $f3, #$ff\n',
                         'vendor_release:\n    mov $f1, #$84\n    mov $f2, #$5c\n'
                         '    mov a, $8F\n    mov $f3, a\n    mov $8F, #$00\n')
        source = replace(source, '    mov $f1, #$81\n', '    mov $f1, #$85\n')
        source = replace(source, '    mov $fa, #$10\n    mov $f1, #$80\n',
                         '    mov $fa, #$10\n    mov $f1, #$84\n')
        source = replace(source, '    mov $f4, #$00\nvendor_poll:\n',
                         '    mov $f4, #$00\n    call vendor_init_effect_dsp\nvendor_poll:\n')
        # The promoted player copies its built-in sources to the DSP
        # directory above the echo and samples, below the IPL mapping.
        source = replace(source, '    mov $f2, #$5d\n    mov $f3, #$06\n',
                         '    mov $f2, #$5d\n    mov $f3, #$FF\n')
        # A first F7 with delay zero can keep the initialized ring. Put
        # that ring in the unused first entry of the relocated directory.
        source = replace(source, '    mov $f2, #$6d\n    mov $f3, #$80\n',
                         '    mov $f2, #$6d\n    mov $f3, #$FF\n')
        source = replace(source, '.byte $00,$07,$00,$07,$09,$07,$09,$07\n',
                         (effects / 'vendor_echo_lookahead.asm').read_text() + '\n')
        source = replace(source, '.org $0700\n.byte $a3,$33,$33,$33,$33,$dd,$dd,$dd,$dd\n'
                         '.byte $a3,$01,$23,$43,$21,$0f,$ed,$cd,$ef\n', '.org $0700\n')
        authored_samples = (ROOT / 'firmware/sgb/samples.asm').read_text().split('.org $0600\n', 1)[1]
        source = replace(source, '.org $0800\n', '.org $0720\n' + authored_samples + '\n.org $0800\n')
        gain = (effects / 'vendor_poly_gain.asm').read_text()
        gain, song_fade_update = gain.split('\n.org $2AF1\n', 1)
        gain, gain_extension = gain.split('vendor_publish_held_peers:\n', 1)
        gain_queues, gain_live = gain.split('.org $0350\n', 1)
        gain_step, gain_sustain = gain_live.split('.org $06A0\n', 1)
        gain_queue, gain_fade = gain_queues.split('.org $2632\n', 1)
        echo_queue, echo_off = (effects / 'vendor_poly_echo.asm').read_text().split('.org $06D4\n', 1)
        source = replace(source, '.org $0400\n', '\n.org $0350\n' + gain_step + '\n'
                         + echo_queue + '\n.org $0400\n')
        source = replace(source, '.org $0700\n', '\n.org $06A0\n' + gain_sustain
                         + '\n.org $06D4\n' + echo_off + '\n.org $0700\n')
        percussion_parse, percussion_live = (effects / 'vendor_percussion.asm').read_text().split('vendor_queue_percussion_base:\n', 1)
        source = replace(source, '.org $0600\n', percussion_parse + '\n.org $0600\n')
        envelope = (effects / 'vendor_pitch_envelope.asm').read_text()
        envelope_control, envelope_runtime = envelope.split('.org $208F\n', 1)
        envelope_runtime, envelope_offset = envelope_runtime.split('.org $1600\n', 1)
        source = replace(source, '.org $0800\n', envelope_control + '\n.org $0800\n')
        fade = (effects / 'vendor_vibrato_fade.asm').read_text()
        fade_solo, fade_live = fade.split('.org $2984\n', 1)
        source = replace(source, '.org $0800\n', fade_solo + '\n.org $0800\n')
        source = replace(source, 'vendor_instrument:\n    mov a, $49\n'
                         '    cmp a, #$02\n    beq vendor_instrument_ok\n'
                         '    cmp a, #$0a\n    bne vendor_bad\nvendor_instrument_ok:\n',
                         'vendor_instrument:\n    mov a, $49\n'
                         '    cmp a, #$40\n    bcs vendor_bad\n')
        source = replace(source, '    mov a, $0512\n    beq vendor_assets_done\n',
                         '    mov a, $0512\n    and a, #$7F\n    beq vendor_assets_done\n')
        assets_start = source.index('    mov a, $4c3c\n')
        assets_header = source.index('vendor_asset_header:\n', assets_start)
        source = source[:assets_start] + '    jmp vendor_load_asset\n' + source[assets_header:]
        source = replace(source, '    mov a, $61\n    cmp a, #$3b\n    bcc vendor_bad\n'
                         '    cmp a, #$4b\n    bcs vendor_bad\n',
                         '')
        source = replace(source, '    mov a, $0514\n    mov $67, a\n    mov a, $66\n'
                         '    cmp a, $67\n    bcc vendor_asset_fits\n'
                         '    bne vendor_bad\n    mov a, $0513\n    mov $67, a\n'
                         '    mov a, $65\n    cmp a, $67\n    bcc vendor_asset_fits\n'
                         '    beq vendor_asset_fits\n    jmp vendor_bad\n',
                         '    .byte $ba,$65,$5a,$6a\n'
                         '    bcc vendor_asset_fits\n    beq vendor_asset_fits\n    jmp vendor_brr_invalid\n')
        # BRR's loop flag is only consulted when the decoder reaches END.
        source = replace(source, '    bne vendor_asset_end\n    mov a, $67\n'
                         '    and a, #$02\n    bne vendor_bad\n', '    bne vendor_asset_end\n')
        source = replace(source, '    mov a, $64\n    beq vendor_bad\nvendor_asset_copy:\n',
                         '    mov a, $64\n    beq vendor_asset_unvisited_loop\nvendor_asset_copy:\n')
        directory_start = source.index('    .byte $cd, $00\nvendor_asset_directory:\n')
        directory_end = source.index('; Authored pitch curve', directory_start)
        source = (source[:directory_start] + '    jmp vendor_copy_asset_directory\n'
                  'vendor_assets_done:\n    ret\n' + source[directory_end:])
        # Leave space for the restart-time catalog validation before the score pool.
        asset_code = (effects / 'vendor_assets.asm').read_text()
        asset_code, asset_lookup = asset_code.split('vendor_locate_sample:\n', 1)
        asset_lookup, asset_tail = asset_lookup.split('vendor_is_uploaded_instrument:\n', 1)
        asset_code, asset_directories = asset_code.split('vendor_asset_unvisited_loop:\n', 1)
        asset_directories, asset_sources = asset_directories.split('vendor_source_available:\n', 1)
        asset_directories, asset_copy = asset_directories.split('vendor_copy_asset_directory:\n', 1)
        source = replace(source, '.org $1000\n', '.org $1000\n' +
                         asset_code + 'vendor_source_available:\n' + asset_sources +
                         'vendor_is_uploaded_instrument:\n' + asset_tail + '\n')
        boundary, handoff = (effects / 'vendor_pattern_boundary.asm').read_text().split('\n.org $1550\n', 1)
        handoff, completion = handoff.split('\n.org $0E4C\n', 1)
        completion, boundary_controls = completion.split('\n.org $1A28\n', 1)
        boundary_controls, defer_echo = boundary_controls.split('\n.org $1AE8\n', 1)
        boundary_controls, boundary_pan = boundary_controls.split('\n.org $0788\n', 1)
        boundary_pan, mask_tail_pan = boundary_pan.split('\n.org $1343\n', 1)
        boundary_pan, tail_pan = boundary_pan.split('\n.org $207D\n', 1)
        source = replace(source, '.org $07A0\n', '.org $0788\n' + boundary_pan + '\n.org $07A0\n')
        defer_echo, echo_handoff = defer_echo.split('\n.org $0FE8\n', 1)
        echo_dispatch, echo_handoff = echo_handoff.split('\n.org $235C\n', 1)
        echo_handoff, echo_action = echo_handoff.split('\n.org $28E8\n', 1)
        source = replace(source, '.org $1200\n', boundary + '\n.org $1240\n')
        source += '\n' + (effects / 'vendor_effects.asm').read_text()
        presets = (effects / 'effect_presets.asm').read_text()
        effect_voices = (effects / 'vendor_effect_voices.asm').read_text()
        source += pack_effect_descriptors(presets, effect_voices)
        source = replace(source, 'vendor_end_ok:\n', 'vendor_end_ok:\n    mov $90, #$00\n')
        source = replace(source, '    cmp a, #$3c\n    bcs vendor_bad\n    cmp a, #$3b\n',
                         '    cmp a, #$4c\n    bcs vendor_bad\n    cmp a, #$4b\n')
        source = replace(source, 'vendor_opcode:\n    beq vendor_pattern_done\n',
                         'vendor_opcode:\n    beq vendor_call_return\n')
        source = replace(source, '    cmp a, #$ed\n    beq vendor_track_volume\n',
                         '    cmp a, #$ed\n    beq vendor_track_volume\n'
                         '    cmp a, #$ef\n    beq vendor_call_enter\n')
        source += '\n.org $1A28\n' + boundary_controls + '\n' + (effects / 'vendor_calls.asm').read_text()
        source = replace(source, 'vendor_call_return:\n    mov a, $90\n    beq vendor_pattern_done\n',
                         'vendor_call_return:\n    mov a, $90\n    bne vendor_resume_call\n'
                         '    mov a, $96\n    bne vendor_duet_track_end\n'
                         '    jmp vendor_end_solo_pattern\nvendor_resume_call:\n')
        source = replace(source, 'vendor_end_ok:\n', 'vendor_end_ok:\n    mov $96, #$00\n'
                         '    mov $9a, #$00\n    mov $AD, #$00\n    call vendor_reset_phrase_progress\n'
                         '    mov $95, #$00\n    mov $97, #$00\n    mov $9C, #$00\n'
                         '    mov $C0, #$00\n    mov $C1, #$00\n    mov $C3, #$00\n    mov $9B, #$00\n'
                         '    mov $6D, #$00\n    mov $10, #$00\n    mov $1F, #$00\n'
                         '    mov $A3, #$00\n'
                         '    call vendor_reset_pitch_envelopes\n'
                         '    call vendor_reset_vibrato\n    call vendor_reset_tremolo\n'
                         '    call vendor_reset_mix_slides\n')
        # A long phrase list can consume over 2 KiB in repeated table reads.
        # Keep a traversal bound separate from the checked upload extent.
        source = replace(source, '    mov $28, #$00\n    mov $29, #$08\n    mov $45, #$00\n    mov $46, #$00\n',
                         '    mov a, #$00\n    .byte $8D,$41,$DA,$28  ; Initial checked reads.\n'
                         '    .byte $FD,$DA,$45     ; Clear the low phrase and event counts.\n'
                         '    mov a, $B3\n    and a, #$01\n    mov $AE, a  ; Force wide traversal on retry.\n')
        source = replace(source, '    inc $45\n    mov a, $45\n    cmp a, #$09\n',
                         '    inc $45\n    mov a, $45\n    cmp a, #$41\n')
        # Narrow and wide validation reuse the same history bytes. Each
        # pass starts with no wide predecessor records.
        source = replace(source, '    mov a, $43\n    mov $20, a\n'
                         '    mov a, $44\n    mov $21, a\nvendor_phrase:\n',
                         '    .byte $BA,$43,$DA,$20,$DA,$B5  ; Start cursor and root.\n'
                         '    mov $EE, #$00                  ; No finite-call read allowance used.\n'
                         '    mov $B4, #$00\nvendor_phrase:\n')
        source = replace(source, '    mov $B4, #$00\nvendor_phrase:\n',
                         '    mov $B4, #$00\n    .byte $38,$01,$B3  ; Retain only the wide retry flag.\n    mov a, $3D\n'
                         '    bne local_reset_phrase_voices\n    mov $B2, #$00\n'
                         'local_reset_phrase_voices:\n    call vendor_reset_voice_settings\nvendor_phrase:\n')
        source = replace(source, '    mov a, $43\n    or a, $44\n    beq vendor_song_done\n    inc $45\n',
                         '    jmp vendor_phrase_dispatch\nvendor_play_phrase:\n    inc $45\n')
        source = replace(source, '    cmp a, #$41\n    bcs vendor_bad\n',
                         '    call vendor_count_phrase\n')
        # Track the number of timed events independently of the read budget.
        # The diagnostic player keeps its older, separate bound.
        source = replace(source, '    inc $46\n    mov a, $46\n    cmp a, #$81\n    bcs vendor_bad\n',
                         '    call vendor_count_timed_event\n')
        table_start = source.index('    mov $47, #$00\nvendor_table:\n')
        table_end = source.index('    mov a, $24\n    or a, $25\n    beq vendor_pattern_done\n', table_start)
        source = source[:table_start] + '    jmp vendor_portable_table\nvendor_single_start:\n' \
            '    mov $AF, #$00\n    mov $5F, #$00\n' + source[table_end:]
        source = replace(source, '    mov $21, a\n    mov $30, #$00\nvendor_track:\n',
                         '    mov $21, a\n    mov x, $9A\n    call vendor_restore_voice_settings\n'
                         'vendor_track:\n')
        source = replace(source, '    beq vendor_track_volume\n    cmp a, #$ef\n',
                         '    beq vendor_track_volume\n'
                         '    cmp a, #$EA\n    beq vendor_channel_transpose\n'
                         '    cmp a, #$E9\n    beq vendor_global_transpose\n'
                         '    cmp a, #$F4\n    beq vendor_fine_tune\n'
                         '    cmp a, #$ef\n')
        source = replace(source, '    beq vendor_tempo\n    cmp a, #$ed\n',
                         '    beq vendor_tempo\n    cmp a, #$E8\n    beq vendor_tempo_fade\n    cmp a, #$ed\n')
        source = replace(source, 'vendor_control:\n    cmp a, #$f6\n',
                         'vendor_control:\n    cmp a, #$E4\n    bcc local_control_operand\n'
                         '    beq vendor_vibrato_off\n'
                         '    cmp a, #$F3\n    beq vendor_pitch_envelope_off\n'
                         '    cmp a, #$EC\n    beq vendor_tremolo_off\n    cmp a, #$f6\n')
        source = replace(source, '    beq vendor_echo_setup\n    jmp vendor_bad\n',
                         '    beq vendor_echo_setup\n    cmp a, #$F8\n'
                         '    beq vendor_echo_slide\n    cmp a, #$FA\n'
                         '    beq vendor_percussion_base\n    cmp a, #$F1\n'
                         '    beq vendor_pitch_envelope\n    cmp a, #$F2\n'
                         '    beq vendor_pitch_envelope\n    cmp a, #$F0\n'
                         '    beq vendor_vibrato_fade\n    cmp a, #$EB\n'
                         '    beq vendor_tremolo_on\n    cmp a, #$F9\n'
                         '    beq vendor_skip_detached_slide\n    jmp vendor_bad\n')
        source = replace(source, '    beq vendor_instrument\n    cmp a, #$e1\n',
                         '    beq vendor_instrument\n    cmp a, #$E3\n    beq vendor_vibrato_on\n    cmp a, #$e1\n')
        source = replace(source, 'vendor_pan:\n    mov a, $49\n',
                         'vendor_pan:\n    mov a, $96\n    beq vendor_static_pan\n'
                         '    call vendor_queue_static_pan\n'
                         'vendor_static_pan:\n'
                         '    mov a, $49\n    and a, #$C0\n    mov $B7, a\n'
                         '    mov a, $49\n    and a, #$1F\n')
        source = replace(source, '    beq vendor_pan\n    cmp a, #$e5\n',
                         '    beq vendor_pan\n    cmp a, #$E2\n    beq vendor_pan_slide\n'
                         '    cmp a, #$E6\n    beq vendor_song_volume_slide\n'
                         '    cmp a, #$EE\n    beq vendor_voice_volume_slide\n    cmp a, #$e5\n')
        source = replace(source, 'vendor_volume:\n    mov a, $49\n',
                         'vendor_volume:\n    mov a, $96\n    bne vendor_queue_song_gain\n'
                         '    mov a, $49\n')
        source = replace(source, 'vendor_track_volume:\n    mov a, $49\n',
                         'vendor_track_volume:\n    mov a, $96\n    bne vendor_set_pending_voice_gain\n'
                         'vendor_store_track_gain:\n    mov a, $49\n')
        source = replace(source, 'vendor_tempo:\n    mov a, $49\n    beq vendor_bad\n'
                         '    mov $32, a\n    jmp vendor_track\n',
                         'vendor_tempo:\n    jmp vendor_queue_tempo\n')
        source = replace(source, '    and a, #$04\n    mov $37, a\n',
                         '    call vendor_echo_mask\n    mov $37, a\n')
        source = replace(source, 'vendor_echo_setup:\n',
                         'vendor_echo_setup:\n    jmp vendor_dispatch_echo_setup\n'
                         'vendor_echo_setup_initial:\n')
        source = replace(source, '    cmp a, #$10\n    bcs vendor_bad\n    mov $3a, a\n',
                         '    cmp a, #$10\n    bcs vendor_bad\n    call vendor_limit_echo_delay\n'
                         '    mov $3a, a\n')
        source = replace(source, '    bne vendor_control_operand\n    mov $37, #$00\n'
                         '    call vendor_echo_apply\n    jmp vendor_track\n',
                         '    beq vendor_echo_off\n')
        # Try the common operand-taking commands before empty-opcode
        # controls. The latter are checked without consuming an operand.
        source = replace(source, 'vendor_control_operand:\n', 'local_control_operand:\n')
        source = replace(source, 'vendor_echo_send:\n',
                         'vendor_echo_send:\n    jmp vendor_dispatch_echo_send\n'
                         'vendor_echo_send_initial:\n')
        source = replace(source, '    mov $39, a\n    call vendor_echo_apply\n',
                         '    mov $39, a\n    mov a, $3d\n'
                         '    beq vendor_track\n    call vendor_request_echo_enable\n'
                         '    call vendor_publish_echo_send\n')
        source = replace(source, '    mov $3c, a\n    call vendor_echo_apply\n',
                         '    mov $3c, a\n    call vendor_apply_echo_setup\n')
        source = replace(source, '    mov a, $3d\n    beq vendor_track\n    call vendor_play\n    jmp vendor_track\n',
                         '    jmp vendor_duet_note\n')
        source = replace(source, '    cmp a, #$c8\n    beq vendor_bad\n', '')
        source = replace(source, '    cmp a, #$ca\n    bcs vendor_bad\n    mov a, $30\n',
                         '    cmp a, #$CA\n    bcc local_pitched_event\n    jmp vendor_percussion_note\n'
                         'local_pitched_event:\nvendor_count_event:\n    mov a, $30\n')
        score_body_start = source.index('vendor_play:\n')
        score_body_end = source.index('vendor_fir_addresses:\n')
        body = source[score_body_start:score_body_end]
        body = re.sub(r'    mov \$f2, #(\$2[0-7])\n', r'    mov a, #\1\n    call vendor_select_voice\n', body)
        body = replace(body, '    mov a, $54\n    beq vendor_resident_pitch\n    mov a, $36\n'
                       '    cmp a, #$02\n    bne vendor_resident_pitch\n',
                       '    mov a, $54\n    beq vendor_resident_pitch\n'
                       '    call vendor_is_uploaded_instrument\n    bcc vendor_resident_pitch\n')
        body = replace(body, '    mov $f3, #$02\n    mov a, #$25\n',
                       '    mov a, $59\n    bmi local_noise_srcn\n'
                       '    cmp a, #$02\n    bcs local_write_pcm_srcn\n'
                       '    or a, #$24\n    bra local_write_pcm_srcn\n'
                       'local_noise_srcn:\n    mov a, #$00\n'
                       'local_write_pcm_srcn:\n    mov $f3, a\n    mov a, #$25\n')
        for old, address in (('4c3d', '4c31'), ('4c3e', '4c32'), ('4c3f', '4c33')):
            high_address = f'{int(address, 16) + 256:04x}'
            body = replace(body, f'    mov a, ${old}\n',
                           f'    mov x, $55\n    mov a, $50\n    bne local_high_{address}\n'
                           f'    mov a, ${address}+x\n    bra local_env_{address}\n'
                           f'local_high_{address}:\n    mov a, ${high_address}+x\nlocal_env_{address}:\n')
        body = replace(body, '    and a, #$7f\n    mov $4c, a\n    clrc\n    adc a, $4c\n'
                       '    mov x, a\n    mov a, vendor_pitch+x\n    mov $60, a\n'
                       '    .byte $3d\n    mov a, vendor_pitch+x\n    mov $61, a\n',
                       '    call vendor_base_pitch\n')
        tune_start = body.index('    mov a, $4c\n    cmp a, #$18\n')
        tune_end = body.index('    mov a, #$22\n    call vendor_select_voice\n', tune_start)
        body = (body[:tune_start] + '    call vendor_select_uploaded_wave\n'
                       '    call vendor_tuned_pitch\n'
                       '    mov a, $66\n    mov $60, a\n    mov a, $67\n    mov $61, a\n'
                       '    call vendor_begin_vibrato\n'
                       '    mov a, $60\n    mov $66, a\n    mov a, $61\n    mov $67, a\n'
                + body[tune_end:])
        body = replace(body, 'vendor_resident_pitch:\n',
                       'vendor_resident_pitch:\n    call vendor_select_sample_wave\n'
                       '    call vendor_begin_vibrato\n')
        body = replace(body, 'vendor_play:\n    mov a, $4f\n',
                       'vendor_play:\n    mov a, $96\n    bne vendor_timer_started\n    mov a, $4f\n')
        # Credit up to two timer pulses lost to first-event setup in the
        # solo player. Keep only a fractional credit that leaves the first
        # sequencer tick pending. Later events keep the continuous phase.
        # Bit 1 remains set until this first event completes. A note slide
        # uses it to project the opening fraction before its first carry.
        body = replace(body, '    mov $4f, #$01\nvendor_timer_started:\n',
                       '    mov $4f, #$03\n    mov a, $32\n    asl a\n'
                       '    bcs local_solo_phase_done\n    mov $41, a\n'
                       'local_solo_phase_done:\nvendor_timer_started:\n')
        body = replace(body, '    mov $f2, #$5c\n    mov $f3, #$04\n    mov a, $42\n',
                       '    mov a, $42\n    cmp a, #$c8\n    beq vendor_play_tie\n'
                       '    mov a, $96\n    bne local_poly_note_ready\n'
                       '    mov a, $9E\n    and a, $9F\n    bne vendor_wait\n'
                       'local_poly_note_ready:\n    mov a, $42\n')
        body = replace(body, '    beq vendor_gate_off\n    dec $40\n    mov a, $40\n'
                       '    bne vendor_duration_tick\nvendor_gate_off:\n'
                       '    mov $f2, #$5c\n    mov $f3, #$04\n',
                       '    beq vendor_duration_tick\n    dec $40\n    bne vendor_duration_tick\n'
                       '    call vendor_score_gate_off\n')
        initial = body.index('    mov a, $35\n', body.index('vendor_voice_volume:\n'))
        publish = body.index('    mov a, #$20\n    call vendor_select_voice\n', initial)
        body = body[:initial] + '''    .byte $8d,$ff                ; MOV Y,#255: unattenuated master gain.
vendor_scale_song_gain:
    mov a, $35
    .byte $cf                    ; MUL YA: Y is the scaled song gain.
    mov a, $31
    and a, #$0f
    .byte $5d                    ; MOV X,A
    mov a, vendor_velocity+x
    .byte $cf,$dd                ; Y = velocity × scaled song gain / 256
    .byte $eb,$34,$cf,$dd        ; Y = previous × voice gain / 256
    .byte $cf,$dd                ; Square the combined level (A holds Y).
    mov $4b, a
    call vendor_interpolate_pan_onset
    call vendor_pan_phase
''' + body[publish:]
        # Keep the older diagnostic renderer's individual measured values
        # and linear tables when assembling that separate firmware.
        pan = portable_pan()
        for table, count, entries in (
                ('vendor_velocity', 16, portable_velocity()),
                ('vendor_pan_right', 21, pan)):
            label = f'{table}:\n'
            start = source.index(label) + len(label)
            end = source.index('\n', start)
            if len(entries) != count:
                raise ValueError(f'{table} has the wrong number of entries')
            source = source[:start] + '.byte ' + ','.join(f'${entry:02x}' for entry in entries) + source[end:]
        body = replace(body, '    mov $f2, #$5c\n    mov $f3, #$00\n    mov $f2, #$4c\n'
                       '    mov $f3, #$04\n    inc $d7\n    mov a, $d7\n    bne vendor_wait\n'
                       '    inc $d8\n    bra vendor_wait\n',
                       '    jmp vendor_duet_keyon\n')
        gate_start = body.index('    mov a, $31\n    lsr a\n')
        gate_end = body.index('    jmp vendor_duet_keyon\n', gate_start)
        body = body[:gate_start] + '    call vendor_gate_length\n' + body[gate_end:]
        volume_start = body.index('vendor_voice_volume:\n') + len('vendor_voice_volume:\n')
        volume_end = body.index('    call vendor_gate_length\n', volume_start)
        volume = 'vendor_publish_volume:\n' + body[volume_start:volume_end] + '    ret\n'
        body = (body[:volume_start] + '    call vendor_publish_pitched_volume\n'
                + body[volume_end:] + volume)
        body = replace(body, '    bcc vendor_profile_boundary\n    mov a, $74\n'
                       '    bne vendor_duration_tick\n',
                       '    bcc vendor_pulse\n    call vendor_tempo_fade_tick\n'
                       '    mov a, $10\n    beq local_echo_slide_tick_done\n'
                       '    call vendor_echo_slide_tick\nlocal_echo_slide_tick_done:\n'
                       '    call vendor_solo_modulation_tick\n'
                       '    mov a, $AD\n    bne vendor_duration_tick\n')
        body = replace(body, 'vendor_wait:\n    call vendor_service\n',
                       'vendor_wait:\n    call vendor_service_after_pan\n')
        body = replace(body, '    call vendor_gate_pulse\n    mov a, $41\n',
                       '    call vendor_solo_modulation\n    mov a, $41\n')
        duration_tick = body.index('vendor_duration_tick:\n')
        body = body[:duration_tick] + '''vendor_duration_tick:
    dec $3f
    bne vendor_pulse
    .byte $32,$4F             ; Clear the first-event clock marker.
    ret
''' + volume
        # These targets remain within a short branch of their only caller.
        # Avoid a synthetic inverse branch plus jump in DSP voice setup.
        for label in ('vendor_timer_started', 'vendor_voice_volume'):
            body = body.replace(label, 'local_' + label.removeprefix('vendor_'))
        # A channel write does not change DSPADDR. Advance adjacent addresses
        # directly where the intervening code has no other DSP accesses.
        for register in (0x21, 0x23, 0x24, 0x25, 0x26, 0x27):
            body = body.replace(f'    mov a, #${register:02x}\n    call vendor_select_voice\n',
                                '    inc $f2\n')
        # Uploaded patches retain priority. The resident patch writer
        # uses the same DSP registers regardless of which voice is due.
        resident_patch = body.index('    inc $f2\n    mov $f3, #$00\n', body.index('vendor_resident_pitch:\n'))
        resident_patch_end = body.index('local_voice_volume:\n', resident_patch)
        body = (body[:resident_patch] + '    inc $f2\n    call vendor_resident_instrument\n'
                + body[resident_patch_end:])
        # A voice starts at a multiple of 16, so form its DSP address
        # inline for the nonadjacent writes that cannot use INC DSPADDR.
        body = re.sub(r'    mov a, #\$2([0-7])\n    call vendor_select_voice\n',
                      r'    mov a, $9A\n    or a, #$0\1\n    mov $f2, a\n', body)
        # Resolve the current gate before publishing gains for the new note.
        # This keeps the old note's mix in place during the gate calculation.
        body = replace(body, '    call vendor_publish_pitched_volume\n    call vendor_gate_length\n'
                       '    jmp vendor_duet_keyon\n',
                       '    call vendor_gate_length\n    call vendor_publish_pitched_volume\n'
                       '    mov a, $96\n'
                       '    bne local_poly_pitch_slide\n'
                       '    call vendor_prepare_pitch_slide\n'
                       '    jmp vendor_duet_keyon\n'
                       'local_poly_pitch_slide:\n    call vendor_prepare_poly_envelope\n'
                       '    jmp vendor_duet_keyon\n')
        body = replace(body, 'vendor_rest:\n    mov $40, #$00\n',
                       'vendor_rest:\n    mov x, $9A\n    call vendor_start_queued_slide\n'
                       '    call vendor_continue_solo_slide\n'
                       '    call vendor_score_gate_off\n'
                       '    jmp vendor_wait_after_rest_echo\n')
        body = replace(body, '    call vendor_gate_lookup\n', '')
        body = replace(body, '    mov $74, #$00\n    mov $75, #$00\n    mov $76, #$00\n', '')
        source = source[:score_body_start] + body + source[score_body_end:]
        source = source.replace('.org $1000\n', '\n.org $0E4C\n' + completion + '\n' +
                                (effects / 'vendor_pitch_slide.asm').read_text() +
                                '\n.org $0FE8\n' + echo_dispatch +
                                '\n.org $1000\n')
        phrase_repeat = (effects / 'vendor_phrase_repeat.asm').read_text()
        phrase_repeat, repeat_extension = phrase_repeat.split('; REPEAT_EXTENSION\n', 1)
        repeat_extension, repeat_gaps = repeat_extension.split('; REPEAT_GAPS\n', 1)
        repeat_extension, repeat_history_code = repeat_extension.split('; REPEAT_HISTORY_CODE\n', 1)
        phrase_repeat, counted_target = phrase_repeat.split('vendor_check_counted_target:\n', 1)
        counted_target, count_phrase = counted_target.split('\n.org $052A\n', 1)
        count_phrase, wide_loop = count_phrase.split('\n.org $1409\n', 1)
        check_wide_terminal, wide_loop = wide_loop.split('\n.org $1460\n', 1)
        wide_loop, wide_counted = wide_loop.split('\n.org $226B\n', 1)
        wide_counted, wide_repeat_store = wide_counted.split('\n.org $1473\n', 1)
        wide_repeat_store, rewind_loop = wide_repeat_store.split('\n.org $14E6\n', 1)
        rewind_loop, solo_dispatch = rewind_loop.split('\n.org $05DB\n', 1)
        solo_dispatch, first_counted = solo_dispatch.split('\n.org $0715\n', 1)
        first_counted, check_repeat_active = first_counted.split('\n.org $0533\n', 1)
        check_repeat_active, replay_wide_counted = check_repeat_active.split('\n.org $037F\n', 1)
        replay_wide_counted, wide_repeat_target = replay_wide_counted.split('\n.org $1A89\n', 1)
        source = replace(source, '.org $0388\n', '.org $037F\n' + replay_wide_counted + '\n.org $0388\n')
        poly_tempo, pending_controls = (effects / 'vendor_poly_tempo.asm').read_text().split('.org $248D\n', 1)
        poly_tempo = replace(poly_tempo, '.org $1494\n', '.org $1460\n' + wide_loop + '\n.org $1494\n')
        poly_tempo, tempo_set = poly_tempo.split('.org $07D8\n', 1)
        pending_controls, tempo_helpers = pending_controls.split('; TEMPO_HELPERS\n', 1)
        source = replace(source, '.org $0800\n', '.org $07D8\n' + tempo_set + '\n.org $0800\n')
        pending_controls, tempo_key = pending_controls.split('.org $229B\n', 1)
        tempo_key, tempo_queue = tempo_key.split('.org $23C5\n', 1)
        tremolo = (effects / 'vendor_tremolo.asm').read_text()
        tremolo_control, tremolo_live = tremolo.split('.org $1A90\n', 1)
        tremolo_live, tremolo_rest = tremolo_live.split('vendor_tremolo_solo_note:\n', 1)
        tremolo_control, tremolo_seed = tremolo_control.split('.org $06D4\n', 1)
        source = replace(source, '.org $06D4\n', tremolo_seed + '''
.org $06CD
vendor_wait_after_rest_echo:
    mov $40, #$00
    jmp vendor_wait_after_echo_parameters
.org $06D4
''')
        pan_phase = (effects / 'vendor_pan_phase.asm').read_text()
        inheritance = (effects / 'vendor_inherit.asm').read_text()
        pan_queue, pan_cancel = (effects / 'vendor_queue_pan.asm').read_text().split('\n.org $16EC', 1)
        pan_origin, pan_bound = (effects / 'vendor_render_pan.asm').read_text().split('\n.org $2132', 1)
        source = source.replace('.org $1700\n',
                                '\n'.join((poly_tempo, '.org $14E6\n' + rewind_loop,
                                           phrase_repeat, '.org $1550\n' + handoff,
                                           (effects / 'vendor_save_pan.asm').read_text(),
                                           tremolo_control, '.org $1600\n' + envelope_offset,
                                           pan_phase, inheritance, '.org $16EC' + pan_cancel, '.org $1700\n')))
        source += '\n.org $1A89\n' + wide_repeat_target + '\n.org $1A90\n' + tremolo_live
        source += '''
vendor_solo_modulation_tick:
    call vendor_vibrato_score_tick
    jmp vendor_tremolo_score_tick
vendor_solo_modulation:
    mov a, $15
    beq local_pitch_slide_tick_done
    call vendor_pitch_slide_pulse
local_pitch_slide_tick_done:
    call vendor_vibrato_pulse
    jmp vendor_mix_slide_pulse
'''
        duet, count_note = (effects / 'vendor_duet.asm').read_text().split('.org $2998\n', 1)
        count_note, timer_batch = count_note.split('; TIMER_BATCH_PHASE\n', 1)
        count_note, voice_settings = count_note.split('.org $23E4\n', 1)
        source += '\n.org $1AE8\n' + defer_echo + '\n.org $1b00\n' + duet
        source += '\n' + (effects / 'vendor_poly_pan.asm').read_text()
        continuation, due_gain = (effects / 'vendor_continuation_gain.asm').read_text().split(
            '\nvendor_prepare_due_gain:\n', 1)
        solo_voice = (effects / 'vendor_solo_voice_gain.asm').read_text()
        solo_voice_main, solo_voice_extension = solo_voice.split('; SOLO_VOICE_GAIN_EXTENSION\n', 1)
        drop_solo_pan, solo_voice_origin, solo_voice_target, solo_voice_command, solo_voice_end = (
            '.org $' + part for part in solo_voice_main.split('.org $')[1:])
        source += '\n' + solo_voice_target.replace('.org $1FAE', '.org $1FB0') + '\n.org $1FBE\n' + continuation + '\n'
        source += '\n' + (effects / 'vendor_echo_slide.asm').read_text()
        source += '\n.org $207D\n' + tail_pan
        source += '\n.org $208F\n' + envelope_runtime
        source += '\n' + (effects / 'vendor_fade.asm').read_text()
        source += '\n.org $2132' + pan_bound
        effect_voices = effect_voices.split('vendor_effect_a_masks:', 1)[0]
        source += '\n.org $2140\n' + replace(
            effect_voices, 'vendor_setup_effect_voices:\n    mov $C9, a\n',
            'vendor_setup_effect_voices:\n    mov $C9, a\n    call vendor_clear_noise_voices\n')
        tie = (effects / 'vendor_tie.asm').read_text()
        tie = replace(tie, '    mov $AD, a\n    call vendor_play\n',
                      '    mov $AD, a\n    call vendor_setup_solo_modulation\n    call vendor_play\n')
        tie = tie.split('.org $2230\n', 1)[1]
        tie, count_events = tie.split('\n.org $1400\n', 1)
        count_events, solo_entry = count_events.split('\n.org $0E3A\n', 1)
        solo_entry, convert_entry = solo_entry.split('\n.org $0712\n', 1)
        convert_entry, poly_entry = convert_entry.split('\n.org $0700\n', 1)
        poly_entry, wide_tie = poly_entry.split('\n.org $11EE\n', 1)
        source = replace(source, '.org $0E4C\n', '.org $0E3A\n' + solo_entry + '\n.org $0E4C\n')
        source = replace(source, '.org $0E3A\n', solo_voice_origin + '\n.org $0E3A\n')
        source = replace(source, '.org $0720\n', '.org $0712\n' + convert_entry + '\n.org $0720\n')
        source = replace(source, '.org $0700\n', '.org $0700\n' + poly_entry + '\n')
        source += '\n.org $2230\n' + tie
        source = replace(source, '.org $1440\n', '.org $1400\n' + count_events + '\n.org $1409\n'
                         + check_wide_terminal + '\n.org $1440\n')
        source = replace(source, '.org $1240\n', '.org $1240\n' +
                         (effects / 'vendor_gate.asm').read_text() + '\n')
        source += '\n' + solo_voice_command + '\n.org $229B\n' + tempo_key
        source += '\n' + gain_queue
        source += '\n' + pan_queue
        source += '\n.org $235C\n' + echo_handoff
        source += '\n' + (effects / 'vendor_read_word.asm').read_text()
        source += '\n.org $23C5\n' + tempo_queue
        source += '\n.org $23E4\n' + voice_settings
        source += '\n' + (effects / 'vendor_tracks.asm').read_text()
        source += '\n' + solo_voice_end + '\n.org $248D\n' + pending_controls
        mix_slide, mix_origin = (effects / 'vendor_mix_slide.asm').read_text().split('\n.org $266A', 1)
        mix_slide, mix_records = mix_slide.split('\n.org $2620', 1)
        source += '\n' + mix_slide
        source += '\nvendor_prepare_due_gain:\n' + due_gain + '\n.org $2620' + mix_records
        source += '\n.org $2632\n' + gain_fade
        source += '\n.org $266A' + mix_origin
        source += '\n.org $2680\n' + '.byte $00\n' * 128
        source += '\n' + (effects / 'vendor_pitch_controls.asm').read_text()
        pan_interp = (effects / 'vendor_interpolate_pan.asm').read_text()
        pan_interp, projection = pan_interp.split('\nvendor_project_pan_fraction:\n', 1)
        pan_interp, solo_pan_onset = pan_interp.split('.org $0FD8\n', 1)
        pan_interp, pan_dispatch = pan_interp.split('.org $0DB3\n', 1)
        source += '\n' + pan_interp
        source += '\n' + (effects / 'vendor_poly_vibrato.asm').read_text()
        source += '\n.org $28E8\n' + echo_action + '\n' + (effects / 'vendor_tempo_fade.asm').read_text()
        source += '\n.org $2984\n' + fade_live
        source += '\n.org $2998\n' + count_note
        source += '\n' + pan_origin
        source += '\n' + (effects / 'vendor_vibrato.asm').read_text()
        source += '\n.org $2AF1\n' + song_fade_update
        echo_code, echo_boundary, echo_state, echo_restart = re.split(
            r'\n(?=\.org \$(?:0450|0507|078E)\n)', (effects / 'vendor_echo_config.asm').read_text())
        source = replace(source, '.org $0600\n',
                         echo_boundary + '\n.org $0600\n')
        scan, scan_controls = (effects / 'vendor_tie_lookahead.asm').read_text().split('; SOLO_LOOKAHEAD_CONTROLS\n', 1)
        scan_controls, scan_lengths = scan_controls.split('; SOLO_LOOKAHEAD_LENGTHS\n', 1)
        scan_lengths, scan_call = scan_lengths.split('; SOLO_LOOKAHEAD_CALL\n', 1)
        source = replace(source, '.org $0600\n', '.org $05C0\n' + scan_lengths + '\n.org $0600\n')
        source = replace(source, '.org $0E24\n', '.org $0DF8\n' + scan_controls + '\n' +
                         drop_solo_pan + '\n.org $0E24\n')
        save_master, install_master = (effects / 'vendor_master_handoff.asm').read_text().split(
            'vendor_set_default_gain:\n', 1)
        default_master, install_master = install_master.split('vendor_install_master_gain:\n', 1)
        source = replace(source, '.org $05C0\n', echo_state + '\n.org $052A\n' + count_phrase +
                         '\n.org $0533\n' + check_repeat_active + '\n.org $05C0\n')
        # The old DIR page now holds echo lookahead and directory install.
        # The following gain helper follows that code inside its $06D4 bound.
        source = replace(source, '.org $06A0\n', '\nvendor_set_default_gain:\n' + default_master)
        source = replace(source, '.org $1200', '.org $11EE\n' + wide_tie + '\n.org $1200')
        source = replace(source, '.org $07A0\n', echo_restart + '\n.org $07A0\n')
        # A separate IPL block keeps caller score, samples, directory and
        # mutable voice data outside the resident executable's upload.
        echo_address = 0x5000
        poly_envelope = (effects / 'vendor_poly_envelope.asm').read_text()
        poly_envelope, save_envelope = poly_envelope.split('; SAVE_POLY_ENVELOPE\n', 1)
        poly_envelope, service_voice = poly_envelope.split('; SERVICE_OPENING_VOICE\n', 1)
        source = replace(source, '.org $0400\n', '.org $03F2\n' +
                         service_voice.rstrip() + '\n.org $0400\n')
        source = replace(source, 'vendor_phrase:\n    call vendor_word\n    mov a, $20\n'
                         '    mov $22, a\n    mov a, $21\n    mov $23, a\n',
                         'vendor_phrase:\n    .byte $BA,$20,$DA,$E8\n    call vendor_word\n'
                         '    .byte $BA,$20,$DA,$22\n')
        # Preserve the qualified boot upload length. The guest is released
        # after the IPL transfer, so a change here shifts the video phase.
        extension_end = 0x5B5F  # Exclusive. Phrase histories start at $5B80.
        voice_gain = (effects / 'vendor_poly_voice_gain.asm').read_text()
        voice_gain, gain_rewind = voice_gain.split('.org $1AF1\n', 1)
        gain_rewind, voice_reassign = gain_rewind.split('.org $0FB8\n', 1)
        source = replace(source, '.org $0FE8\n', '.org $0FB8\n' + voice_reassign +
                         '\n.org $0FD8\n' + solo_pan_onset + '\n.org $0FE8\n')
        source = replace(source, '.org $1b00\n', '.org $1AF1\n' + gain_rewind + '\n.org $1b00\n')
        # Insert the tempo helpers into checked gaps before the next section.
        tempo_gaps = {'0434': '0440', '2374': '2380', '24B5': '24C0', '15F6': '1600',
                      '20F6': '2100', '1615': '1620', '07F2': '0800'}
        tempo_helpers, resident_pair_start = tempo_helpers.split('; RESIDENT_PAIR_START\n', 1)
        resident_pair_start, resident_pair_phase = resident_pair_start.split('; RESIDENT_PAIR_PHASE\n', 1)
        resident_pair_start, poly_timer_enable = resident_pair_start.split('local_enable_poly_timer:\n', 1)
        for part in tempo_helpers.split('.org $')[1:]:
            position, body = part.split('\n', 1)
            marker = f'.org ${tempo_gaps[position]}\n'
            source = replace(source, marker, f'.org ${position}\n{body.rstrip()}\n' + marker)
        echo_order = (effects / 'vendor_echo_order.asm').read_text()
        echo_helpers, echo_extension = echo_order.split('; ECHO_ORDER_EXTENSION\n', 1)
        echo_order_gaps = {'1485': '1494', '2979': '2984', '1FB6': '1FBE', '0E5C': '0E64'}
        for part in echo_helpers.split('.org $')[1:]:
            position, body = part.split('\n', 1)
            marker = f'.org ${echo_order_gaps[position]}\n'
            source = replace(source, marker, f'.org ${position}\n{body.rstrip()}\n' + marker)
        score_state = (effects / 'vendor_score_state.asm').read_text()
        score_state, wide_progress = score_state.split('\n.org $146C\n', 1)
        source = replace(source, '.org $1485\n', '.org $146C\n' + wide_progress + '\n.org $1473\n'
                         + wide_repeat_store + '\n.org $1485\n')
        resident_profiles = (effects / 'vendor_resident_instruments.asm').read_text()
        resident_lookup, resident_render = resident_profiles.split('; RESIDENT_INSTRUMENT_RENDER\n', 1)
        resident_render, silent_resident = resident_render.split('; SILENT_RESIDENT_INSTRUMENT\n', 1)
        source = replace(source, '.org $2289\n', '.org $225B\n' + resident_lookup +
                         '\n.org $226B\n' + wide_counted + '\n.org $2289\n')
        source = replace(source, 'local_voice_volume:\n',
                         '    bra local_voice_volume\n' + resident_render + '\nlocal_voice_volume:\n')
        # Reuse the bytes freed by the two hard-coded percussion patches.
        percussion_live += '\n' + silent_resident
        source = replace(source, '.org $0600\n', '.org $05DB\n' + solo_dispatch + '\n.org $0600\n')
        source = replace(source, '.org $0720\n', '.org $0715\n' + first_counted + '\n.org $0720\n')
        # Bound each fixed-address helper by the following section.
        repeat_gap_ends = {'147F': '1485', '1490': '1494', '15ED': '15F6',
                           '2357': '235C', '236D': '2374', '2475': '247C', '28F8': '2900'}
        for part in repeat_gaps.split('.org $')[1:]:
            position, body = part.split('\n', 1)
            marker = f'.org ${repeat_gap_ends[position]}\n'
            source = replace(source, marker, f'.org ${position}\n{body.rstrip()}\n' + marker)
        # The portable mixer already calculates volume above. Reclaim the
        # diagnostic-only measured volume routine for the repeat traversal.
        repeat_start = source.index('vendor_measured_volume:\n')
        repeat_end = source.index('\n.org $1400', repeat_start)
        source = (source[:repeat_start] + repeat_history_code +
                  '\n.org $1339\n' + resident_pair_start + '\n.org $1343\n' + mask_tail_pan +
                  '\n.org $1354\n' + (effects / 'vendor_base_pitch.asm').read_text() + source[repeat_end:])
        # Both channels can use the same curve. The portable gate uses
        # vendor_gate.asm, so neither of these diagnostic tables is needed.
        source = re.sub(r'vendor_pan_left:\n\.byte [^\n]+\n', '', source, count=1)
        source = re.sub(r'vendor_quantization:\n\.byte [^\n]+\n', '', source, count=1)
        # Pack the four authored eight-tap FIRs contiguously. Computing the
        # register addresses leaves room for pan projection below $0DB3.
        filters_start = source.index('vendor_fir_addresses:\n')
        filters_end = source.index('vendor_velocity:\n', filters_start)
        source = source[:filters_start] + '''vendor_owned_filters:
.byte $7f,$00,$00,$00,$00,$00,$00,$00
.byte $60,$1f,$00,$00,$00,$00,$00,$00
.byte $40,$20,$10,$08,$04,$02,$01,$00
.byte $20,$20,$20,$1f,$00,$00,$00,$00
''' + source[filters_end:]
        source = replace(source, '    mov a, vendor_fir_addresses+x\n    mov $f2, a\n',
                         '    clrc\n    adc a, #$10\n    mov $f2, a\n')
        source = replace(source, '    .byte $cd, $00\nvendor_fir:',
                         '    .byte $cd, $00\n    mov a, #$0f\nvendor_fir:')
        # CMP X leaves A intact after each address increment.
        source = replace(source, '    xcn a\n    mov $4d, a\n',
                         '    asl a\n    asl a\n    asl a\n    mov $4d, a\n')
        source = replace(source, '    mov a, vendor_all_fir_addresses+x\n',
                         '    mov a, x\n    xcn a\n    or a, #$0f\n')
        source = replace(source, '.org $0DF8\n', '.org $0D89\nvendor_project_pan_fraction:\n'
                         + projection + '\n.org $0DB3\n' + pan_dispatch + '\n.org $0DF8\n')
        solo_pan_poll = (effects / 'vendor_solo_pan_poll.asm').read_text()
        solo_pan_poll, pan_clip = solo_pan_poll.split('\n.org $2228\n', 1)
        pan_finish, pan_clip = pan_clip.split('\n.org $22A8\n', 1)
        pan_clip, pan_tail = pan_clip.split('\n.org $1AF9\n', 1)
        source = replace(source, '.org $1b00\n', '.org $1AF9\n' + pan_tail + '\n.org $1b00\n')
        note_sections = re.split(r'^; SLIDE_NOTE_(\w+)\n',
                                 (effects / 'vendor_slide_notes.asm').read_text(), flags=re.M)
        note_code = dict(zip(note_sections[1::2], note_sections[2::2], strict=True))
        source = replace(source, '.org $1A28\n', solo_pan_poll + '\nvendor_install_master_gain:\n' +
                         install_master + '\n.org $1A28\n')
        source = replace(source, '.org $225B\n', save_master + '\n.org $225B\n')
        source = replace(source, '.org $2230\n', '.org $2228\n' + pan_finish + '\n.org $2230\n')
        source = replace(source, '.org $22B0\n', '.org $22A8\n' + pan_clip + '\n.org $22B0\n')
        onset_tremolo = (effects / 'vendor_tremolo_onset.asm').read_text()
        poly_mix = (effects / 'vendor_poly_tremolo.asm').read_text()
        poly_mix, gain_fields = poly_mix.split('\nvendor_load_poly_mix:\n', 1)
        source = replace(source, '.org $1FB0\n', 'vendor_load_poly_mix:\n' + gain_fields +
                         'vendor_tremolo_solo_note:\n' + tremolo_rest + '\n.org $1FB0\n')
        queued = (effects / 'vendor_queued_pitch_slide.asm').read_text()
        queued_main, queued_extension = queued.split('; QUEUED_SLIDE_EXTENSION\n', 1)
        queued_early, queue_resume = queued_main.split('; QUEUED_SLIDE_RESUME\n', 1)
        queue_resume, queued_late = queue_resume.split('; QUEUED_SLIDE_RESUME_END\n', 1)
        source = replace(source, '.org $0FB8\n', queued_early + queued_late + '\n.org $0FB8\n')
        projection_pitch, step_pitch = (effects / 'vendor_pitch_projection.asm').read_text().split(
            '; PITCH_PROJECTION_STEP\n', 1)
        step_pitch, project_distance = step_pitch.split('; PITCH_PROJECTION_DISTANCE\n', 1)
        source = replace(source, '.org $0FB8\n', step_pitch + '\n.org $0FB8\n')
        # Free bounded slots for the fractional multiply and the voice
        # copier. These endpoints stay within a short branch of their callers.
        for target in ('asset_fits', 'asset_end', 'asset_copy', 'asset_read', 'assets_done'):
            source = re.sub(rf'\bvendor_{target}\b', f'local_vendor_{target}', source)
        source = source.replace('.org $11EE\n', project_distance + '\n.org $11EE\n')
        # These targets fit short branches. The vacated bytes hold helpers
        # without extending either boot upload or moving live SPC state.
        for target in ('fir', 'echo_fir', 'resident_pitch', 'pulse', 'duration_tick', 'gate_off',
                       'setup_effect_next', 'effect_level', 'setup_effect_voice', 'effect_gain_next',
                       'effect_gain_voice', 'arm', 'stage', 'stage_stop', 'boundary_tail',
                       'boundary_commit_end', 'boundary_find_end', 'pan_phase_done',
                       'reset_voice_slot', 'save_active_vibrato', 'restore_active_vibrato',
                       'resume_call', 'pattern_done', 'event', 'control', 'empty_voice',
                       'score_gate_busy', 'use_uploaded', 'instrument_ok', 'static_pan',
                       'poly_vibrato_next', 'poly_vibrato_phase', 'poly_vibrato_voice',
                       'tempo_decreasing', 'tempo_fade_done', 'tempo_fade_end',
                       'vibrato_start', 'vibrato_begin_done', 'vibrato_install',
                       'vibrato_done', 'vibrato_pitch', 'release_hold', 'gate_hold',
                       'queue_static_done', 'queue_pan_done', 'poly_pan_sample_origin',
                       'service_done', 'loader', 'stop'):
            source = re.sub(rf'\bvendor_{target}\b', f'local_vendor_{target}', source)
        source = source.replace('    beq vendor_wait\n', '    beq local_vendor_wait\n')
        source = replace(source, 'vendor_wait:\n', 'vendor_wait:\nlocal_vendor_wait:\n')
        source = source.replace('    beq vendor_ack\n', '    beq local_vendor_ack\n')
        source = source.replace('vendor_ack:\n', 'vendor_ack:\nlocal_vendor_ack:\n')
        noise_slots = ('2228', '1240', '16EC', '2680', '1A89', '0350')
        noise_blocks = re.split(r'(?=^\.org )', (effects / 'vendor_noise.asm').read_text(), flags=re.M)[1:]
        for end, block in zip(noise_slots, noise_blocks, strict=True):
            marker = f'.org ${end}\n'
            source = replace(source, marker, block + '\n' + marker)
        note_slots = {'1A28': ('ONSET', 'TUNING', 'SCALE'), '221C': ('RENDER', 'BASE', 'HANDOFF'),
                      '1400': ('APPLY',), '2357': ('CLEAR',), '2632': ('TARGET',)}
        for end, names in note_slots.items():
            marker = f'.org ${end}\n'
            source = replace(source, marker, ''.join(note_code[name] for name in names) + '\n' + marker)
        # Insert the new parser and runtime into the bounded code gaps.
        slide_slots = {
            'AFTER_PAN_TABLE': '0D89', 'BEFORE_TRACK': '05DB',
            'AFTER_SOLO_TRACK': '0600', 'BEFORE_WIDE_TEMPO': '1440',
            'BEFORE_VOICE_HANDOFF': '0FB8',
            'BEFORE_ECHO_TARGETS': '2979', 'BEFORE_TEMPO_KEY': '229B',
            'BEFORE_SONG_FADE': '2AF1', 'BEFORE_WIDE_COUNT': '226B',
            'BEFORE_PAIR_START': '1339', 'BEFORE_ECHO_ACTION': '28E8',
            'BEFORE_BOUNDARY_ECHO': '1A28',
        }
        continuation = (effects / 'vendor_continuation_slide.asm').read_text()
        slide_extension = []
        slide_slots_code = {}
        for section in re.split(r'^; CONTINUATION_', continuation, flags=re.M)[1:]:
            name, code = section.split('\n', 1)
            if name == 'EXTENSION':
                slide_extension.append(code)
                continue
            end = slide_slots[name.removeprefix('SLOT_')]
            slide_slots_code[end] = slide_slots_code.get(end, '') + code
        for end, code in slide_slots_code.items():
            if end == '0600':
                continue
            marker = f'.org ${end}\n'
            if end == '2AF1':
                code = save_envelope + '\n' + code
            if end == '28E8':
                code = queue_resume + code
            next_origin = '.org $05E5\n' if end == '05DB' else marker
            source = replace(source, marker, code + '\n' + next_origin)
        source_head, source_tail = source.split('vendor_compare_wide_segment:\n', 1)
        wide_compare, source_tail = source_tail.split('.org $0600\n', 1)
        source = source_head + slide_slots_code['0600'] + '.org $0600\n' + source_tail
        source = replace(source, '.org $0350\n',
                         'vendor_compare_wide_segment:\n' + wide_compare + '\n.org $0350\n')
        source = replace(source, '    mov a, $2680+x\n    mov $24, a\n'
                         '    mov a, $2681+x\n    mov $25, a\n'
                         '    jmp vendor_select_solo_renderer\n',
                         '    jmp vendor_store_solo_track\n')
        source = replace(source, '.org $2475\n', """
vendor_validate_continuation_slide:
    call vendor_read_note_slide
    jmp vendor_track
.org $2475
""")
        source = replace(source, '.org $0D89\n', """
vendor_store_solo_track:
    mov a, $2680+x
    mov $24, a
    mov a, $2681+x
    mov $25, a
    jmp vendor_select_solo_renderer
.org $0D89
""")
        source = replace(source, 'vendor_effect_pitch:\n', note_code['SOLO_PHASE'] + 'vendor_effect_pitch:\n')
        source = replace(source, '.org $11EE\n', 'vendor_copy_asset_directory:\n' +
                         asset_copy + '\nvendor_asset_unvisited_loop:\n' +
                         asset_directories + '\n.org $11FB\n')
        timer_batch += (effects / 'vendor_poly_clock.asm').read_text()
        echo_code = replace(echo_code, 'vendor_apply_due_echo_setup:\n',
                            'local_enable_poly_timer:\n' + poly_timer_enable +
                            resident_pair_phase + '\nvendor_apply_due_echo_setup:\n')
        combined = assemble(long_branches(source + '\n' + echo_code + '\nvendor_queue_percussion_base:\n'
                                          + percussion_live + '\n' + poly_envelope + '\n'
                                          + poly_mix + '\n'
                                          + (effects / 'vendor_amplifier.asm').read_text()
                                          + '\nvendor_locate_sample:\n' + asset_lookup
                                          + '\nvendor_check_counted_target:\n' + counted_target
                                          + '\n' + voice_gain + '\nvendor_publish_held_peers:\n'
                                          + gain_extension + '\n'
                                          + (effects / 'vendor_short_pan.asm').read_text() + '\n'
                                          + solo_voice_extension + '\n' + echo_extension
                                          + '\n' + score_state + scan + scan_call + '\n' + repeat_extension
                                          + '\n' + onset_tremolo + queued_extension + projection_pitch
                                          + '\n' + '\n'.join(slide_extension)
                                          + '\n' + note_code['QUEUED_PITCH'] + note_code['START']
                                          + '\n' + timer_batch),
                        'spc', 0x0200)
        if any(combined[0x0480 - 0x0200:0x0500 - 0x0200]):
            raise ValueError('portable vendor code overlaps the pan and pitch settings')
        if any(combined[0x0540 - 0x0200:0x05C0 - 0x0200]):
            raise ValueError('portable vendor code overlaps the per-voice modulation records')
        if any(combined[0x05F8 - 0x0200:0x0600 - 0x0200]):
            raise ValueError('portable vendor code overlaps the solo vibrato and tremolo state')
        if any(combined[0x2680 - 0x0200:0x2780 - 0x0200]):
            raise ValueError('portable vendor code overlaps the score voice records')
        if any(combined[0x2900:echo_address - 0x0200]):
            raise ValueError('portable vendor code overlaps caller score or sample space')
        if len(combined) > extension_end - 0x0200:
            raise ValueError(f'portable vendor extension exceeds its fixed transfer by {len(combined) - (extension_end - 0x0200)} bytes')
        # The host installs this block before releasing the cartridge.
        # A fixed transfer length keeps guest/host startup phase independent
        # of small changes to the SPC program's executable byte count.
        return combined[:0x2900], combined[echo_address - 0x0200:].ljust(
            extension_end - echo_address, b'\x00')
    payload = assemble(long_branches(source), 'spc', 0x0200)
    if len(payload) > 0x1900:
        raise ValueError('vendor payload overlaps reserved score space')
    return payload


def build(*, selection_wait=False):
    payload = build_payload(selection_wait=selection_wait)
    host = (ROOT / 'firmware/sgb/host.asm').read_text()
    host = replace(host, '    stz $2a\n', '    stz $2a\n    stz $5a\n    stz $5b\n    stz $60\n    stz $61\n    stz $62\n')
    host = replace(host, '    cmp #$c4\n    bne driver_ready\n', '    cmp #$db\n    bne driver_ready\n')
    host = replace(host, '    cmp #$ca\n    bne poll_packets\n',
                   '    cmp #$ca\n    beq driver_version_known\n    cmp #$db\n    bne poll_packets\n')
    host = replace(host, '    cmp #$ca\n    bne stop_control_ready\n',
                   '    cmp #$ca\n    beq stop_all_control\n    cmp #$db\n    bne stop_control_ready\n')
    host = replace(host, 'own_sound:\n', '''own_sound:
    lda $0101
    beq vendor_effect_b
    cmp #$80
    bne unsupported_early
vendor_effect_b:
    lda $0102
    beq vendor_attributes
    cmp #$80
    bne unsupported_early
vendor_attributes:
    lda $0103
    and #$c0
    cmp #$c0
    beq unsupported_early
    lda $0104
    cmp #$80
    beq vendor_send_score
    cmp #$04
    bcs unsupported_early
vendor_send_score:
    jmp vendor_host_send
''')
    host = replace(host, '    lda $0103\n    sta $2141\n', 'vendor_host_send:\n    lda $0103\n    sta $2141\n')
    host = replace(host, 'send_effects:\n    lda $0101\n    sta $2141\n    lda $0102\n    sta $2142\n',
                   'send_effects:\n    stz $2141\n    stz $2142\n')
    host = replace(host, '\npoll:\n', '''
poll:
    lda $2142
    cmp #$e2
    bne vendor_host_poll
    jmp unsupported_owned
vendor_host_poll:
''')
    host = replace(host, '    inc $25\n',
                   '    inc $25\n    stz $54\n    stz $5c\n    rep #$20\n    lda.w #$2b00\n    sta $52\n    lda.w #$3b00\n    sta $5e\n    sep #$20\n')
    host = replace(host, 'destination_valid:\n    sep #$20',
                   'destination_valid:\n    jsr vendor_block\n    sep #$20')
    host = replace(host, 'jump_valid:\n    sta $44', 'jump_valid:\n    jsr vendor_complete\n    sta $44')
    host = replace(host, 'transfer_jump:\n    stz $2141\n', '''transfer_jump:
; Supply a trusted exclusive source end, outside the score/code/sample regions.
; The game cannot upload this descriptor or resident code.
    lda #$10
    sta $2142
    lda #$05
    sta $2143
    lda #$01
    sta $2141
    lda $47
    sta $2140
    jsr wait_echo
    lda $5a
    sta $2141
    stz $2140
    lda #$00
    jsr wait_echo
    lda $5b
    sta $2141
    lda #$01
    sta $2140
    jsr wait_echo
    lda $60
    sta $2141
    lda #$02
    sta $2140
    jsr wait_echo
    lda $62
    sta $2141
    lda #$03
    sta $2140
    jsr wait_echo
    lda $63
    sta $2141
    lda #$04
    sta $2140
    jsr wait_echo
    stz $2142
    lda #$04
    sta $2143
    lda #$07
    sta $47
    stz $2141
''')
    host += '''
vendor_block:
    lda $42
    cmp.w #$3b00
    bcs vendor_asset_block
    cmp $52
    bne vendor_invalid
    clc
    adc $40
    cmp.w #$3b01
    bcs vendor_invalid
    sta $52
    lda.w #$0001
    sta $54
    rts
vendor_asset_block:
    cmp.w #$4b08
    beq vendor_directory_block
    cmp.w #$4c3c
    beq vendor_descriptor_block
    cmp $5e
    bne vendor_invalid
    clc
    adc $40
    cmp.w #$4b01
    bcs vendor_invalid
    sta $5e
    lda $5c
    .byte $09, $01, $00
    sta $5c
    rts
vendor_directory_block:
    lda $40
    cmp.w #$0004
    bne vendor_invalid
    lda $5c
    .byte $29, $02, $00
    bne vendor_invalid
    lda $5c
    .byte $09, $02, $00
    sta $5c
    rts
vendor_descriptor_block:
    lda $40
    cmp.w #$0006
    bne vendor_invalid
    lda $5c
    .byte $29, $04, $00
    bne vendor_invalid
    lda $5c
    .byte $09, $04, $00
    sta $5c
    rts
vendor_complete:
    lda $42
    cmp.w #$0400
    bne vendor_invalid
    lda $54
    beq vendor_previous_bank
    lda $52
    cmp.w #$2b06
    bcc vendor_invalid
    sta $5a
    stz $60
    stz $61
vendor_previous_bank:
    lda $5a
    cmp.w #$2b06
    bcc vendor_invalid
    lda $5c
    beq vendor_manifest_done
    cmp.w #$0007
    bne vendor_invalid
    lda.w #$0001
    sta $60
    lda $5e
    sta $62
vendor_manifest_done:
    lda $42
    rts
vendor_invalid:
    jmp invalid_list_wide
'''
    # Newly added SOUND guards can be beyond the relative-branch range.
    guard = 0
    def far(match):
        nonlocal guard
        guard += 1
        inverse = {'bne': 'beq', 'beq': 'bne', 'bcs': 'bcc', 'bcc': 'bcs'}[match[1]]
        label = f'vendor_host_guard_{guard}'
        return f'    {inverse} {label}\n    jmp unsupported\n{label}:\n'
    host = re.sub(r'    (bne|beq|bcs|bcc) unsupported_early\n', far, host)
    host = re.sub(r'    (bne|beq|bcs|bcc) vendor_invalid\n', lambda m: far(m).replace('jmp unsupported', 'jmp vendor_invalid'), host)
    host = host.replace('    bra poll\n', '    jmp poll\n')
    host = assemble(host, 'host', 0x8000, {'payload_size': len(payload), 'entry_token': ((len(payload)+2)|1)&255})
    if len(host) > 4096:
        raise ValueError('vendor host overlaps payload')
    rom = bytearray(0x40000)
    rom[:len(host)] = host
    rom[0x1000:0x1000+len(payload)] = payload
    rom[0x7fc0:0x7fd5] = b'GBB VENDOR MUSIC EXP '
    rom[0x7fd5:0x7fda] = bytes((0x20, 0, 8, 0, 1))
    rom[0x7ffc:0x8000] = bytes((0, 0x80, 0, 0x80))
    checksum = (sum(rom) + 510) & 65535
    rom[0x7fdc:0x7fe0] = (checksum^65535).to_bytes(2, 'little') + checksum.to_bytes(2, 'little')
    return bytes(rom)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--selection-wait', action='store_true',
                        help='enable the bounded experimental prior-tempo wait')
    args = parser.parse_args()
    try:
        image = build(selection_wait=args.selection_wait)
        with args.output.open('xb') as output:
            output.write(image)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(hashlib.sha256(image).hexdigest())
