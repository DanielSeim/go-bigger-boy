#include "settings_persistence.hpp"

#include "gbb/frontend_logging.hpp"

#include "gameboy/display_palette.hpp"
#include "gbb/settings.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <utility>

namespace {
bool migrate_legacy_touch_layout(AppSettings& settings) {
    // Versions before the draft-aligned controls used these defaults. Migrate
    // only the known old default pairs so arbitrary custom arrangements stay
    // intact while existing installs receive the corrected spacing.
    const auto near = [](const float actual, const float expected) {
        return std::abs(actual - expected) < 0.0001F;
    };
    auto migrated = false;
    auto& positions = settings.touch.positions;
    if (near(positions[2], 0.77F) && near(positions[3], 0.62F) &&
        near(positions[4], 0.62F) && near(positions[5], 0.78F)) {
        positions[2] = 0.80F;
        positions[4] = 0.58F;
        migrated = true;
    }
    if (near(positions[6], 0.40F) && near(positions[7], 0.91F) &&
        near(positions[8], 0.60F) && near(positions[9], 0.91F)) {
        positions[6] = 0.35F;
        positions[8] = 0.65F;
        migrated = true;
    }
    if (near(positions[12], 0.92F) && near(positions[13], 0.34F)) {
        positions[12] = 0.94F;
        migrated = true;
    }
    if ((near(positions[14], 0.82F) && near(positions[15], 0.54F)) ||
        (near(positions[14], 0.89F) && near(positions[15], 0.54F)) ||
        (near(positions[14], 0.89F) && near(positions[15], 0.60F)) ||
        (near(positions[14], 0.84F) && near(positions[15], 0.60F))) {
        positions[14] = 0.76F;
        positions[15] = 0.60F;
        migrated = true;
    }
    return migrated;
}

std::uint16_t parse_link_port(const std::string& value,
                              const std::uint16_t fallback) {
    try {
        const auto parsed = std::stoul(value);
        return parsed == 0 || parsed > 65535
                   ? fallback
                   : static_cast<std::uint16_t>(parsed);
    } catch (...) {
        return fallback;
    }
}
} // namespace

const char* keyboard_key_setting_name(const SDL_Keycode key) {
    if (key == SDLK_UNKNOWN) return "None";
    if (key == SDLK_LSHIFT) return "Left Shift";
    if (key == SDLK_GRAVE) return "Grave";
    return SDL_GetKeyName(key);
}

SDL_Keycode keyboard_key_from_setting(const std::string& value) {
    // Keep human-readable names stable across SDL versions and preserve the
    // legacy Grave shortcut for existing settings files.
    if (value == "Left Shift" || value == "LShift") return SDLK_LSHIFT;
    if (value == "Grave" || value == "Backquote") return SDLK_GRAVE;
    return SDL_GetKeyFromName(value.c_str());
}

const char* gamepad_button_setting_name(const SDL_GamepadButton button) {
    switch (button) {
    case SDL_GAMEPAD_BUTTON_SOUTH: return "south";
    case SDL_GAMEPAD_BUTTON_EAST: return "east";
    case SDL_GAMEPAD_BUTTON_DPAD_RIGHT: return "dpad_right";
    case SDL_GAMEPAD_BUTTON_DPAD_LEFT: return "dpad_left";
    case SDL_GAMEPAD_BUTTON_DPAD_UP: return "dpad_up";
    case SDL_GAMEPAD_BUTTON_DPAD_DOWN: return "dpad_down";
    default: return SDL_GetGamepadStringForButton(button);
    }
}

SDL_GamepadButton gamepad_button_from_setting(const std::string& value) {
    if (value == "south") return SDL_GAMEPAD_BUTTON_SOUTH;
    if (value == "east") return SDL_GAMEPAD_BUTTON_EAST;
    if (value == "dpad_right") return SDL_GAMEPAD_BUTTON_DPAD_RIGHT;
    if (value == "dpad_left") return SDL_GAMEPAD_BUTTON_DPAD_LEFT;
    if (value == "dpad_up") return SDL_GAMEPAD_BUTTON_DPAD_UP;
    if (value == "dpad_down") return SDL_GAMEPAD_BUTTON_DPAD_DOWN;
    return SDL_GetGamepadButtonFromString(value.c_str());
}

void append_missing_portable_settings(
    const std::filesystem::path& path, const AppSettings& settings,
    const bool has_palette, const bool has_hardware_model,
    const std::array<bool, 8>& has_keyboard,
    const std::array<bool, 8>& has_gamepad,
    const std::array<bool, shortcut_names.size()>& has_shortcuts,
    const bool has_video_mode, const bool has_audio_enabled,
    const bool has_show_fps,
    const bool has_link_diagnostics,
    const bool has_sgb_trace_capture,
    const bool has_touch_scale, const bool has_touch_opacity,
    const bool has_touch_voxel_orbit, const bool has_touch_menu_position,
    const bool has_plugin_discovery,
    const bool has_plugin_require_allowlist,
    const bool has_plugin_path, const bool has_plugin_allow_core,
    const bool has_plugin_require_capability_allowlist,
    const bool has_plugin_allow_capability,
    const std::array<bool, touch_layout_count * touch_control_count>&
        has_touch_positions, const bool has_firmware_enabled,
    const bool has_firmware_directory, const bool has_firmware_model,
    const bool has_startup_mode) {
    const auto complete = has_startup_mode && has_firmware_enabled && has_firmware_directory && has_firmware_model && has_palette && has_hardware_model &&
        std::all_of(has_keyboard.begin(), has_keyboard.end(),
                    [](const bool value) { return value; }) &&
        std::all_of(has_gamepad.begin(), has_gamepad.end(),
                    [](const bool value) { return value; }) &&
        std::all_of(has_shortcuts.begin(), has_shortcuts.end(),
                    [](const bool value) { return value; }) &&
        has_video_mode && has_audio_enabled && has_show_fps &&
        has_link_diagnostics &&
        has_sgb_trace_capture &&
        has_touch_scale &&
        has_touch_opacity && has_touch_voxel_orbit && has_touch_menu_position &&
        has_plugin_discovery && has_plugin_require_allowlist &&
        has_plugin_require_capability_allowlist &&
        std::all_of(has_touch_positions.begin(), has_touch_positions.end(),
                    [](const bool value) { return value; });
    if (complete) return;
    std::ofstream output(path, std::ios::app);
    if (!output) {
        gbb::log_frontend_warning(
            std::string("Could not complete portable settings file: ") +
            path.string());
        return;
    }
    output << "\n# Missing entries added automatically by GBB\n";
    if (!has_startup_mode) output << "boot.Startup = " << gbb::startup_mode_id(settings.startup_mode) << '\n';
    if(!has_firmware_enabled) output << "sgb.FirmwarePlayback = " << (settings.sgb_firmware.enabled?"true":"false") << '\n';
    if(!has_firmware_directory) output << "sgb.FirmwareDirectory = " << gbb::sdl::firmware_directory_setting(settings.sgb_firmware.directory) << '\n';
    if(!has_firmware_model) output << "sgb.FirmwareModel = " << settings.sgb_firmware.model << '\n';
    if (!has_palette) {
        output << "palette = "
               << gameboy::display_palettes[settings.palette].id << '\n';
    }
    if (!has_hardware_model) {
        output << "hardware.Model = "
               << gameboy::hardware_model_id(settings.hardware_model) << '\n';
    }
    if (!has_video_mode) {
        output << "video.Mode = "
               << gameboy::video_mode_info(settings.video_mode).id << '\n';
    }
    if (!has_audio_enabled) {
        output << "audio.Enabled = "
               << (settings.audio_enabled ? "true" : "false") << '\n';
    }
    if (!has_show_fps) {
        output << "video.ShowFps = "
               << (settings.show_fps ? "true" : "false") << '\n';
    }
    if (!has_link_diagnostics) {
        output << "link.Diagnostics = "
               << (settings.link_diagnostics ? "true" : "false") << '\n';
    }
    if (!has_sgb_trace_capture) {
        output << "sgb.TraceCapture = "
               << (settings.sgb_trace_capture ? "true" : "false") << '\n';
    }
    if (!has_plugin_discovery) {
        output << "plugin.Discovery = "
               << (settings.plugin_discovery ? "true" : "false") << '\n';
    }
    if (!has_plugin_require_allowlist) {
        output << "plugin.RequireAllowlist = "
               << (settings.plugin_require_allowlist ? "true" : "false")
               << '\n';
    }
    if (!has_plugin_require_capability_allowlist) {
        output << "plugin.RequireCapabilityAllowlist = "
               << (settings.plugin_require_capability_allowlist ? "true"
                                                                  : "false")
               << '\n';
    }
    if (!has_plugin_path) {
        for (const auto& plugin_path : settings.plugin_paths) {
            output << "plugin.Path = " << plugin_path.string() << '\n';
        }
    }
    if (!has_plugin_allow_core) {
        for (const auto& core_id : settings.plugin_allowed_core_ids) {
            output << "plugin.AllowCore = " << core_id << '\n';
        }
    }
    if (!has_plugin_allow_capability) {
        for (const auto& capability : settings.plugin_allowed_capability_ids) {
            output << "plugin.AllowCapability = " << capability << '\n';
        }
    }
    for (std::size_t index = 0; index < button_names.size(); ++index) {
        if (has_keyboard[index]) continue;
        output << "keyboard." << button_names[index] << " = "
               << keyboard_key_setting_name(settings.bindings.keys[index][0]);
        if (settings.bindings.keys[index][1] != SDLK_UNKNOWN) {
            output << ' '
                   << keyboard_key_setting_name(settings.bindings.keys[index][1]);
        }
        output << '\n';
    }
    for (std::size_t index = 0; index < button_names.size(); ++index) {
        if (has_gamepad[index]) continue;
        output << "gamepad." << button_names[index] << " = "
               << gamepad_button_setting_name(
                      settings.bindings.gamepad_buttons[index])
               << '\n';
    }
    for (std::size_t index = 0; index < shortcut_names.size(); ++index) {
        if (has_shortcuts[index]) continue;
        output << "keyboard." << shortcut_names[index] << " = "
               << keyboard_key_setting_name(settings.bindings.shortcuts[index])
               << '\n';
    }
    if (!has_touch_scale) output << "touch.Size = " << settings.touch.scale << '\n';
    if (!has_touch_opacity) {
        output << "touch.Opacity = " << settings.touch.opacity << '\n';
    }
    if (!has_touch_voxel_orbit) {
        output << "touch.VoxelOrbit = "
               << (settings.touch.voxel_orbit ? "true" : "false") << '\n';
    }
    if (!has_touch_menu_position) {
        output << "touch.MenuPosition = "
               << (settings.touch.menu_top_right ? "top-right" : "top-left")
               << '\n';
    }
    for (std::size_t orientation = 0; orientation < touch_layout_count;
         ++orientation) {
        for (std::size_t control = 0; control < touch_control_count;
             ++control) {
            const auto index = orientation * touch_layout_stride + control * 2;
            const auto entry = orientation * touch_control_count + control;
            if (has_touch_positions[entry]) continue;
            output << "touch." << touch_layout_names[orientation] << '.'
                   << touch_control_names[control] << " = "
                   << settings.touch.positions[index] << ' '
                   << settings.touch.positions[index + 1] << '\n';
        }
    }
}

void write_portable_settings(const std::filesystem::path& preference_directory,
                             const AppSettings& settings) {
    const auto path = portable_settings_path(preference_directory);
    if (path.empty()) return;
    std::ofstream output(path, std::ios::trunc);
    if (!output) {
        gbb::log_frontend_warning(
            std::string("Could not write portable settings file: ") +
            path.string());
        return;
    }
    output << "# Go Bigger Boy portable settings\n"
              "# Copy this file beside another GBB installation to share "
              "these settings.\n"
              "# Add an optional second keyboard key after the first, for "
              "example: Z Y. Set emulator shortcuts to None to disable "
              "them. Android touch controls use a size multiplier and "
              "opacity between 0 and 1 plus separate portrait and landscape "
              "touch layouts. Touch.VoxelOrbit controls touch camera gestures "
              "in voxel modes and Touch.MenuPosition accepts top-left or "
              "top-right. Video.Mode accepts nearest, bilinear, sharp, "
              "integer, lcd, voxel, voxel_shape, or voxel_popup. "
              "Audio.Enabled controls whether the APU generates playback samples. "
              "Video.ShowFps controls the optional frame-rate overlay. "
              "Link.Diagnostics enables the opt-in link "
              "serial, CPU, and game-state trace. "
              "Sgb.TraceCapture enables the opt-in SGB JOYP/checkpoint trace "
              "for Android diagnostics. Plugin.Discovery is opt-in; "
              "Plugin.Path may be repeated and is resolved relative to this file. "
              "Plugin.RequireAllowlist and repeated Plugin.AllowCore restrict "
              "which descriptor identities are trusted. Plugin.RequireCapabilityAllowlist "
              "and repeated Plugin.AllowCapability restrict requested capabilities. "
              "Link.Transport accepts tcp or bluetooth; Bluetooth uses Classic "
              "RFCOMM and the configured service UUID/address.\n\n"
              "palette = "
           << gameboy::display_palettes[settings.palette].id << "\n"
              "hardware.Model = "
           << gameboy::hardware_model_id(settings.hardware_model) << "\n"
           << "boot.Startup = " << gbb::startup_mode_id(settings.startup_mode) << "\n"
              "video.Mode = "
           << gameboy::video_mode_info(settings.video_mode).id << "\n"
              "audio.Enabled = "
           << (settings.audio_enabled ? "true" : "false") << "\n"
              "video.ShowFps = "
           << (settings.show_fps ? "true" : "false") << "\n"
              "link.Diagnostics = "
           << (settings.link_diagnostics ? "true" : "false") << "\n\n";
    output << "sgb.TraceCapture = "
           << (settings.sgb_trace_capture ? "true" : "false") << "\n\n";
    output << "# Experimental desktop-only playback. HLE remains the default.\n"
           << "sgb.FirmwarePlayback = " << (settings.sgb_firmware.enabled?"true":"false") << '\n'
           << "sgb.FirmwareDirectory = " << gbb::sdl::firmware_directory_setting(settings.sgb_firmware.directory) << '\n'
           << "sgb.FirmwareModel = " << settings.sgb_firmware.model << "\n\n";
    output << "plugin.Discovery = "
           << (settings.plugin_discovery ? "true" : "false") << '\n';
    output << "plugin.RequireAllowlist = "
           << (settings.plugin_require_allowlist ? "true" : "false") << '\n';
    output << "plugin.RequireCapabilityAllowlist = "
           << (settings.plugin_require_capability_allowlist ? "true" : "false")
           << '\n';
    output << "link.RemoteHost = " << settings.link_remote_host << '\n';
    output << "link.RemoteBind = " << settings.link_remote_bind << '\n';
    output << "link.RemotePort = " << settings.link_remote_port << '\n';
    output << "link.LanDiscovery = "
           << (settings.link_lan_discovery ? "true" : "false") << '\n';
    output << "link.Transport = " << settings.link_transport << '\n';
    output << "link.BluetoothAddress = " << settings.link_bluetooth_address
           << '\n';
    output << "link.BluetoothServiceUuid = "
           << settings.link_bluetooth_service_uuid << '\n';
    for (const auto& plugin_path : settings.plugin_paths) {
        output << "plugin.Path = " << plugin_path.string() << '\n';
    }
    for (const auto& core_id : settings.plugin_allowed_core_ids) {
        output << "plugin.AllowCore = " << core_id << '\n';
    }
    for (const auto& capability : settings.plugin_allowed_capability_ids) {
        output << "plugin.AllowCapability = " << capability << '\n';
    }
    output << '\n';
    for (std::size_t index = 0; index < button_names.size(); ++index) {
        output << "keyboard." << button_names[index] << " = "
               << keyboard_key_setting_name(settings.bindings.keys[index][0]);
        if (settings.bindings.keys[index][1] != SDLK_UNKNOWN) {
            output << ' '
                   << keyboard_key_setting_name(settings.bindings.keys[index][1]);
        }
        output << '\n';
    }
    output << '\n';
    for (std::size_t index = 0; index < shortcut_names.size(); ++index) {
        output << "keyboard." << shortcut_names[index] << " = "
               << keyboard_key_setting_name(settings.bindings.shortcuts[index])
               << '\n';
    }
    output << '\n';
    output << "touch.Size = " << settings.touch.scale << '\n';
    output << "touch.Opacity = " << settings.touch.opacity << '\n';
    output << "touch.VoxelOrbit = "
           << (settings.touch.voxel_orbit ? "true" : "false") << '\n';
    output << "touch.MenuPosition = "
           << (settings.touch.menu_top_right ? "top-right" : "top-left")
           << "\n\n";
    for (std::size_t orientation = 0; orientation < touch_layout_count;
         ++orientation) {
        for (std::size_t control = 0; control < touch_control_count;
             ++control) {
            const auto index = orientation * touch_layout_stride + control * 2;
            output << "touch." << touch_layout_names[orientation] << '.'
                   << touch_control_names[control] << " = "
                   << settings.touch.positions[index] << ' '
                   << settings.touch.positions[index + 1] << '\n';
        }
    }
    output << '\n';
    for (std::size_t index = 0; index < button_names.size(); ++index) {
        output << "gamepad." << button_names[index] << " = "
               << gamepad_button_setting_name(
                      settings.bindings.gamepad_buttons[index])
               << '\n';
    }
}


float parse_touch_value(const std::string& value, const float fallback,
                        const float minimum, const float maximum) {
    try {
        std::size_t consumed = 0;
        const auto parsed = std::stof(value, &consumed);
        if (consumed != value.size()) return fallback;
        return std::clamp(parsed, minimum, maximum);
    } catch (const std::exception&) {
        return fallback;
    }
}

bool parse_bool_setting(const std::string& value, const bool fallback) {
    std::string normalized = value;
    std::transform(normalized.begin(), normalized.end(), normalized.begin(),
                   [](const unsigned char character) {
                       return static_cast<char>(std::tolower(character));
                   });
    if (normalized == "true" || normalized == "yes" || normalized == "on" ||
        normalized == "1") {
        return true;
    }
    if (normalized == "false" || normalized == "no" || normalized == "off" ||
        normalized == "0") {
        return false;
    }
    return fallback;
}

std::filesystem::path portable_settings_path(
    const std::filesystem::path& preference_directory) {
#ifdef GBB_SETTINGS_PERSISTENCE_TEST_PATH
    // The contract test uses a temporary directory so it cannot modify the
    // checkout's settings.
    return preference_directory / "settings.ini";
#elif defined(__ANDROID__) || defined(_WIN32)
    return preference_directory / "settings.ini";
#else
#if defined(__linux__)
    // An AppImage mount is read-only; extract-and-run is temporary. Keep
    // user changes in the same persistent directory as states and metadata.
    const auto* appimage = std::getenv("APPIMAGE");
    if (appimage != nullptr && *appimage != '\0') {
        return preference_directory.empty() ? std::filesystem::path{}
                                           : preference_directory / "settings.ini";
    }
#endif
    const auto* raw_base = SDL_GetBasePath();
    if (raw_base == nullptr) return {};
    auto directory = std::filesystem::u8path(raw_base).lexically_normal();
    if (directory.filename().empty()) directory = directory.parent_path();
#ifdef __APPLE__
    directory = directory.parent_path().parent_path().parent_path();
#elif !defined(_WIN32)
    if (directory.filename() == "bin") directory = directory.parent_path();
#endif
    return directory / "settings.ini";
#endif
}

InputBindings load_legacy_bindings(const std::filesystem::path& directory) {
    InputBindings bindings;
    if (directory.empty()) return bindings;
    std::ifstream input(directory / "controls.txt");
    auto loaded = bindings.keys;
    for (auto& keys : loaded) {
        long long value = 0;
        if (!(input >> value)) return bindings;
        keys[0] = static_cast<SDL_Keycode>(value);
    }
    std::array<SDL_Keycode, 8> unique_keys{};
    std::transform(loaded.begin(), loaded.end(), unique_keys.begin(),
                   [](const auto& keys) { return keys[0]; });
    if (std::find(unique_keys.begin(), unique_keys.end(), SDLK_UNKNOWN) !=
        unique_keys.end()) return bindings;
    std::sort(unique_keys.begin(), unique_keys.end());
    if (std::adjacent_find(unique_keys.begin(), unique_keys.end()) !=
        unique_keys.end()) {
        return bindings;
    }
    bindings.keys = loaded;

    // Older controls files contain only the eight keyboard bindings.
    auto loaded_gamepad = bindings.gamepad_buttons;
    for (auto& button : loaded_gamepad) {
        int value = 0;
        if (!(input >> value)) return bindings;
        if (value < 0 || value >= SDL_GAMEPAD_BUTTON_COUNT) return bindings;
        button = static_cast<SDL_GamepadButton>(value);
    }
    auto unique_buttons = loaded_gamepad;
    std::sort(unique_buttons.begin(), unique_buttons.end());
    if (std::adjacent_find(unique_buttons.begin(), unique_buttons.end()) !=
        unique_buttons.end()) {
        return bindings;
    }
    bindings.gamepad_buttons = loaded_gamepad;
    return bindings;
}

#ifdef __ANDROID__
void save_legacy_bindings(const std::filesystem::path& directory,
                          const InputBindings& bindings) {
    if (directory.empty()) return;
    std::ofstream output(directory / "controls.txt", std::ios::trunc);
    for (const auto& keys : bindings.keys) {
        output << static_cast<long long>(keys[0]) << '\n';
    }
    for (const auto button : bindings.gamepad_buttons) {
        output << static_cast<int>(button) << '\n';
    }
}
#endif

std::size_t load_legacy_display_palette(
    const std::filesystem::path& directory) {
    if (directory.empty()) return 0;
    std::ifstream input(directory / "palette.txt");
    std::string id;
    if (!(input >> id)) return 0;
    const auto found = std::find_if(
        gameboy::display_palettes.begin(), gameboy::display_palettes.end(),
        [&id](const gameboy::DisplayPalette& palette) {
            return id == palette.id;
        });
    return found == gameboy::display_palettes.end()
               ? 0
               : static_cast<std::size_t>(found -
                                           gameboy::display_palettes.begin());
}

AppSettings load_portable_settings(
    const std::filesystem::path& preference_directory) {
    AppSettings settings;
    const auto path = portable_settings_path(preference_directory);
    const auto document = gbb::read_settings_file(path);
    if (!document.readable) {
        settings.bindings = load_legacy_bindings(preference_directory);
        settings.palette = load_legacy_display_palette(preference_directory);
        write_portable_settings(preference_directory, settings);
        return settings;
    }

    auto loaded_keys = settings.bindings.keys;
    auto loaded_buttons = settings.bindings.gamepad_buttons;
    auto loaded_shortcuts = settings.bindings.shortcuts;
    auto loaded_touch_positions = settings.touch.positions;
    std::array<float, 16> legacy_touch_positions{};
    std::array<bool, 8> has_legacy_touch_positions{};
    bool has_palette = false;
    bool has_hardware_model = false;
    bool has_startup_mode = false;
    bool has_firmware_enabled=false, has_firmware_directory=false, has_firmware_model=false;
    bool has_video_mode = false;
    bool has_audio_enabled = false;
    bool has_show_fps = false;
    bool has_link_diagnostics = false;
    bool has_sgb_trace_capture = false;
    bool has_plugin_discovery = false;
    bool has_plugin_require_allowlist = false;
    bool has_plugin_path = false;
    bool has_plugin_allow_core = false;
    bool has_plugin_require_capability_allowlist = false;
    bool has_plugin_allow_capability = false;
    std::array<bool, 8> has_keyboard{};
    std::array<bool, 8> has_gamepad{};
    std::array<bool, shortcut_names.size()> has_shortcuts{};
    bool has_touch_scale = false;
    bool has_touch_opacity = false;
    bool has_touch_voxel_orbit = false;
    bool has_touch_menu_position = false;
    std::array<bool, touch_layout_count * touch_control_count>
        has_touch_positions{};
    constexpr std::array<const char*, 8> names{{
        "Right", "Left", "Up", "Down", "A", "B", "Select", "Start"}};
    for (const auto& entry : document.entries) {
        const auto& key = entry.key;
        const auto& value = entry.value;
        if (key == "palette") {
            has_palette = true;
            const auto found = std::find_if(
                gameboy::display_palettes.begin(),
                gameboy::display_palettes.end(),
                [&value](const gameboy::DisplayPalette& palette) {
                    return value == palette.id;
                });
            if (found != gameboy::display_palettes.end()) {
                settings.palette = static_cast<std::size_t>(
                    found - gameboy::display_palettes.begin());
            }
            continue;
        }
        if (key == "hardware.Model") {
            has_hardware_model = true;
            settings.hardware_model = gameboy::HardwareModel::automatic;
            for (const auto candidate : gameboy::concrete_hardware_models) {
                if (value == gameboy::hardware_model_id(candidate)) {
                    settings.hardware_model = candidate;
                    break;
                }
            }
            continue;
        }
        if(key=="sgb.FirmwarePlayback") {
            has_firmware_enabled=true;
            settings.sgb_firmware.enabled=parse_bool_setting(value,false);
            continue;
        }
        if(key=="sgb.FirmwareDirectory") {
            has_firmware_directory=true;
            settings.sgb_firmware.directory=gbb::sdl::firmware_directory_from_setting(value);
            continue;
        }
        if(key=="sgb.FirmwareModel") {
            has_firmware_model=true;
            settings.sgb_firmware.model=value; // Invalid models fail at validation, never HLE fallback.
            continue;
        }
        if (key == "video.Mode") {
            has_video_mode = true;
            settings.video_mode = gameboy::video_mode_from_id(value);
            continue;
        }
        if (key == "audio.Enabled") {
            has_audio_enabled = true;
            settings.audio_enabled = parse_bool_setting(
                value, settings.audio_enabled);
            continue;
        }
        if (key == "video.ShowFps") {
            has_show_fps = true;
            settings.show_fps = parse_bool_setting(value, settings.show_fps);
            continue;
        }
        if (key == "boot.Startup") {
            has_startup_mode = true;
            settings.startup_mode = gbb::startup_mode_from_setting(value);
            continue;
        }
        if (key == "link.Diagnostics") {
            has_link_diagnostics = true;
            settings.link_diagnostics = parse_bool_setting(
                value, settings.link_diagnostics);
            continue;
        }
        if (key == "sgb.TraceCapture") {
            has_sgb_trace_capture = true;
            settings.sgb_trace_capture = parse_bool_setting(
                value, settings.sgb_trace_capture);
            continue;
        }
        if (key == "plugin.Discovery") {
            has_plugin_discovery = true;
            settings.plugin_discovery = parse_bool_setting(
                value, settings.plugin_discovery);
            continue;
        }
        if (key == "plugin.RequireAllowlist") {
            has_plugin_require_allowlist = true;
            settings.plugin_require_allowlist = parse_bool_setting(
                value, settings.plugin_require_allowlist);
            continue;
        }
        if (key == "plugin.RequireCapabilityAllowlist") {
            has_plugin_require_capability_allowlist = true;
            settings.plugin_require_capability_allowlist = parse_bool_setting(
                value, settings.plugin_require_capability_allowlist);
            continue;
        }
        if (key == "plugin.Path") {
            has_plugin_path = true;
            if (!value.empty()) settings.plugin_paths.push_back(
                std::filesystem::u8path(value));
            continue;
        }
        if (key == "plugin.AllowCore") {
            has_plugin_allow_core = true;
            if (!value.empty()) settings.plugin_allowed_core_ids.push_back(value);
            continue;
        }
        if (key == "plugin.AllowCapability") {
            has_plugin_allow_capability = true;
            if (!value.empty()) {
                settings.plugin_allowed_capability_ids.push_back(value);
            }
            continue;
        }
        if (key == "link.RemoteHost") {
            if (!value.empty()) settings.link_remote_host = value;
            continue;
        }
        if (key == "link.RemoteBind") {
            if (!value.empty()) settings.link_remote_bind = value;
            continue;
        }
        if (key == "link.RemotePort") {
            settings.link_remote_port =
                parse_link_port(value, settings.link_remote_port);
            continue;
        }
        if (key == "link.LanDiscovery") {
            settings.link_lan_discovery =
                parse_bool_setting(value, settings.link_lan_discovery);
            continue;
        }
        if (key == "link.Transport") {
            if (value == "tcp" || value == "bluetooth") {
                settings.link_transport = value;
            }
            continue;
        }
        if (key == "link.BluetoothAddress") {
            settings.link_bluetooth_address = value;
            continue;
        }
        if (key == "link.BluetoothServiceUuid") {
            if (!value.empty()) settings.link_bluetooth_service_uuid = value;
            continue;
        }
        if (key == "touch.Size") {
            has_touch_scale = true;
            settings.touch.scale = parse_touch_value(
                value, settings.touch.scale, minimum_touch_scale,
                maximum_touch_scale);
            continue;
        }
        if (key == "touch.Opacity") {
            has_touch_opacity = true;
            settings.touch.opacity = parse_touch_value(
                value, settings.touch.opacity, minimum_touch_opacity,
                maximum_touch_opacity);
            continue;
        }
        if (key == "touch.VoxelOrbit") {
            has_touch_voxel_orbit = true;
            settings.touch.voxel_orbit = parse_bool_setting(
                value, settings.touch.voxel_orbit);
            continue;
        }
        if (key == "touch.MenuPosition") {
            has_touch_menu_position = true;
            settings.touch.menu_top_right = value == "top-right";
            continue;
        }
        bool touch_setting = false;
        for (std::size_t orientation = 0; orientation < touch_layout_count;
             ++orientation) {
            for (std::size_t control = 0; control < touch_control_count;
                 ++control) {
                const auto setting_name =
                    std::string("touch.") + touch_layout_names[orientation] +
                    '.' + touch_control_names[control];
                if (key != setting_name) continue;
                touch_setting = true;
                std::istringstream values(value);
                float x = 0.0F;
                float y = 0.0F;
                if (values >> x >> y) {
                    const auto index = orientation * touch_layout_stride +
                                       control * 2;
                    loaded_touch_positions[index] = std::clamp(
                        x, minimum_touch_position, maximum_touch_position);
                    loaded_touch_positions[index + 1] = std::clamp(
                        y, minimum_touch_position, maximum_touch_position);
                    has_touch_positions[orientation * touch_control_count +
                                        control] = true;
                }
            }
        }
        if (touch_setting) continue;
        for (std::size_t index = 0; index < button_names.size(); ++index) {
            if (key != std::string("touch.") + button_names[index]) continue;
            std::istringstream values(value);
            float x = 0.0F;
            float y = 0.0F;
            if (values >> x >> y) {
                legacy_touch_positions[index * 2] = std::clamp(
                    x, minimum_touch_position, maximum_touch_position);
                legacy_touch_positions[index * 2 + 1] = std::clamp(
                    y, minimum_touch_position, maximum_touch_position);
                has_legacy_touch_positions[index] = true;
            }
            break;
        }
        bool shortcut_setting = false;
        for (std::size_t index = 0; index < shortcut_names.size(); ++index) {
            if (key != std::string("keyboard.") + shortcut_names[index]) {
                continue;
            }
            has_shortcuts[index] = true;
            shortcut_setting = true;
            if (value == "None") {
                loaded_shortcuts[index] = SDLK_UNKNOWN;
            } else {
                const auto parsed = keyboard_key_from_setting(value);
                if (parsed != SDLK_UNKNOWN) loaded_shortcuts[index] = parsed;
            }
            break;
        }
        if (shortcut_setting) continue;
        for (std::size_t index = 0; index < names.size(); ++index) {
            if (key == std::string("keyboard.") + names[index]) {
                has_keyboard[index] = true;
                std::array<SDL_Keycode, 2> parsed_keys{
                    SDLK_UNKNOWN, SDLK_UNKNOWN};
                bool parsed_mapping = value == "None";
                const auto whole = parsed_mapping
                                       ? SDLK_UNKNOWN
                                       : keyboard_key_from_setting(value);
                if (whole != SDLK_UNKNOWN) {
                    parsed_keys[0] = whole;
                    parsed_mapping = true;
                } else {
                    std::istringstream values(value);
                    std::string name;
                    std::size_t slot = 0;
                    while (slot < parsed_keys.size() && values >> name) {
                        if (name == "None") {
                            ++slot;
                            parsed_mapping = true;
                            continue;
                        }
                        const auto parsed = keyboard_key_from_setting(name);
                        if (parsed != SDLK_UNKNOWN) {
                            parsed_keys[slot++] = parsed;
                            parsed_mapping = true;
                        }
                    }
                }
                if (parsed_mapping) loaded_keys[index] = parsed_keys;
            } else if (key == std::string("gamepad.") + names[index]) {
                has_gamepad[index] = true;
                const auto parsed = gamepad_button_from_setting(value);
                if (parsed >= 0 && parsed < SDL_GAMEPAD_BUTTON_COUNT) {
                    loaded_buttons[index] = parsed;
                }
            }
        }
    }
    std::vector<SDL_Keycode> unique_keys;
    for (const auto& keys : loaded_keys) {
        for (const auto key : keys) {
            if (key != SDLK_UNKNOWN) unique_keys.push_back(key);
        }
    }
    for (const auto key : loaded_shortcuts) {
        if (key != SDLK_UNKNOWN) unique_keys.push_back(key);
    }
    std::sort(unique_keys.begin(), unique_keys.end());
    if (std::adjacent_find(unique_keys.begin(), unique_keys.end()) ==
        unique_keys.end()) {
        settings.bindings.keys = loaded_keys;
    }
    if (std::adjacent_find(unique_keys.begin(), unique_keys.end()) ==
        unique_keys.end()) {
        settings.bindings.shortcuts = loaded_shortcuts;
    }
    auto unique_buttons = loaded_buttons;
    std::sort(unique_buttons.begin(), unique_buttons.end());
    if (std::adjacent_find(unique_buttons.begin(), unique_buttons.end()) ==
        unique_buttons.end()) {
        settings.bindings.gamepad_buttons = loaded_buttons;
    }
    const auto legacy_position = [&legacy_touch_positions](
                                     const std::size_t index) {
        return std::pair<float, float>{legacy_touch_positions[index * 2],
                                       legacy_touch_positions[index * 2 + 1]};
    };
    const auto legacy_dpad = [&]() {
        float x = 0.0F;
        float y = 0.0F;
        std::size_t count = 0;
        for (std::size_t index = 0; index < 4; ++index) {
            if (!has_legacy_touch_positions[index]) continue;
            x += legacy_touch_positions[index * 2];
            y += legacy_touch_positions[index * 2 + 1];
            ++count;
        }
        return count == 0 ? std::pair<float, float>{0.27F, 0.82F}
                          : std::pair<float, float>{x / count, y / count};
    };
    for (std::size_t orientation = 0; orientation < touch_layout_count;
         ++orientation) {
        const auto dpad = legacy_dpad();
        const auto legacy_controls = std::array<std::pair<float, float>, 5>{
            dpad, legacy_position(4), legacy_position(5),
            legacy_position(6), legacy_position(7)};
        for (std::size_t control = 0; control < touch_control_count;
             ++control) {
            const auto entry = orientation * touch_control_count + control;
            if (has_touch_positions[entry]) continue;
            const auto legacy_index = control == 0 ? 0 : control + 3;
            if (!has_legacy_touch_positions[legacy_index] &&
                (control != 0 ||
                 !std::any_of(has_legacy_touch_positions.begin(),
                              has_legacy_touch_positions.begin() + 4,
                              [](const bool value) { return value; }))) {
                continue;
            }
            const auto index = orientation * touch_layout_stride + control * 2;
            loaded_touch_positions[index] = legacy_controls[control].first;
            loaded_touch_positions[index + 1] = legacy_controls[control].second;
        }
    }
    settings.touch.positions = loaded_touch_positions;
    if (migrate_legacy_touch_layout(settings)) {
        write_portable_settings(preference_directory, settings);
    }
    append_missing_portable_settings(path, settings, has_palette,
                                     has_hardware_model,
                                     has_keyboard, has_gamepad, has_shortcuts,
                                     has_video_mode, has_audio_enabled,
                                     has_show_fps,
                                     has_link_diagnostics,
                                     has_sgb_trace_capture,
                                     has_touch_scale, has_touch_opacity,
                                     has_touch_voxel_orbit,
                                     has_touch_menu_position,
                                     has_plugin_discovery,
                                     has_plugin_require_allowlist,
                                     has_plugin_path, has_plugin_allow_core,
                                     has_plugin_require_capability_allowlist,
                                     has_plugin_allow_capability,
                                     has_touch_positions, has_firmware_enabled,
                                     has_firmware_directory, has_firmware_model,
                                     has_startup_mode);
    return settings;
}

AppSettings load_app_settings(
    const std::filesystem::path& preference_directory) {
    return load_portable_settings(preference_directory);
}

void save_app_settings(const std::filesystem::path& preference_directory,
                       const InputBindings& bindings,
                       const std::size_t palette) {
    if (palette >= gameboy::display_palettes.size()) return;
    auto settings = load_app_settings(preference_directory);
    settings.bindings = bindings;
    settings.palette = palette;
    write_portable_settings(preference_directory, settings);
}

gameboy::VideoMode load_video_mode(const std::filesystem::path& directory) {
    return load_app_settings(directory).video_mode;
}

bool load_link_diagnostics(const std::filesystem::path& directory) {
    if (load_app_settings(directory).link_diagnostics) return true;
    std::error_code error;
    const auto working_directory = std::filesystem::current_path(error);
    if (error || working_directory.empty() || working_directory == directory) {
        return false;
    }
    const auto document = gbb::read_settings_file(
        working_directory / "settings.ini");
    if (!document.readable) return false;
    for (const auto& entry : document.entries) {
        if (entry.key != "link.Diagnostics") continue;
        return parse_bool_setting(entry.value, false);
    }
    return false;
}

gbb::PluginDiscoveryOptions load_plugin_discovery_options(
    const std::filesystem::path& directory) {
    gbb::PluginDiscoveryOptions options;
#ifdef __ANDROID__
    // Native Android packages do not load arbitrary shared libraries. Keep
    // the setting readable for shared portable files, but never activate it.
    static_cast<void>(directory);
    return options;
#else
    const auto settings_path = portable_settings_path(directory);
    if (settings_path.empty()) return options;
    const auto document = gbb::read_settings_file(settings_path);
    if (!document.readable) return options;
    for (const auto& entry : document.entries) {
        if (entry.key == "plugin.Discovery") {
            options.enabled = parse_bool_setting(entry.value, false);
            continue;
        }
        if (entry.key == "plugin.RequireAllowlist") {
            options.require_allowlist = parse_bool_setting(entry.value, false);
            continue;
        }
        if (entry.key == "plugin.RequireCapabilityAllowlist") {
            options.require_capability_allowlist =
                parse_bool_setting(entry.value, false);
            continue;
        }
        if (entry.key != "plugin.Path" || entry.value.empty()) continue;
        auto path = std::filesystem::u8path(entry.value);
        if (path.is_relative()) path = settings_path.parent_path() / path;
        options.paths.push_back(path.lexically_normal());
        continue;
    }
    for (const auto& entry : document.entries) {
        if (entry.key == "plugin.AllowCore" && !entry.value.empty()) {
            options.allowed_core_ids.push_back(entry.value);
        }
        if (entry.key == "plugin.AllowCapability" && !entry.value.empty()) {
            options.allowed_capability_ids.push_back(entry.value);
        }
    }
    return options;
#endif
}

void save_video_mode(const std::filesystem::path& directory,
                     const gameboy::VideoMode mode) {
    auto settings = load_app_settings(directory);
    settings.video_mode = mode;
    write_portable_settings(directory, settings);
}

TouchControlSettings load_touch_control_settings(
    const std::filesystem::path& directory) {
    return load_app_settings(directory).touch;
}

void save_touch_control_settings(const std::filesystem::path& directory,
                                 const float scale, const float opacity) {
    auto settings = load_app_settings(directory);
    settings.touch.scale = std::clamp(scale, minimum_touch_scale,
                                      maximum_touch_scale);
    settings.touch.opacity = std::clamp(opacity, minimum_touch_opacity,
                                        maximum_touch_opacity);
    write_portable_settings(directory, settings);
}

void save_touch_voxel_orbit(const std::filesystem::path& directory,
                            const bool enabled) {
    auto settings = load_app_settings(directory);
    settings.touch.voxel_orbit = enabled;
    write_portable_settings(directory, settings);
}

void save_touch_menu_position(const std::filesystem::path& directory,
                              const bool top_right) {
    auto settings = load_app_settings(directory);
    settings.touch.menu_top_right = top_right;
    write_portable_settings(directory, settings);
}

std::array<float, touch_layout_count * touch_layout_stride>
load_touch_control_layout(const std::filesystem::path& directory) {
    return load_app_settings(directory).touch.positions;
}

void save_touch_control_layout(
    const std::filesystem::path& directory,
    const std::array<float, touch_layout_count * touch_layout_stride>&
        positions) {
    auto settings = load_app_settings(directory);
    for (std::size_t index = 0; index < positions.size(); ++index) {
        settings.touch.positions[index] = std::clamp(
            positions[index], minimum_touch_position, maximum_touch_position);
    }
    write_portable_settings(directory, settings);
}

InputBindings load_bindings(const std::filesystem::path& directory) {
    return load_app_settings(directory).bindings;
}

std::size_t load_display_palette(const std::filesystem::path& directory) {
    return load_app_settings(directory).palette;
}

gameboy::HardwareModel load_hardware_model(
    const std::filesystem::path& directory) {
    return load_app_settings(directory).hardware_model;
}

void save_bindings(const std::filesystem::path& directory,
                   const InputBindings& bindings) {
    save_app_settings(directory, bindings, load_display_palette(directory));
}

void save_display_palette(const std::filesystem::path& directory,
                          const std::size_t palette) {
    save_app_settings(directory, load_bindings(directory), palette);
}

void save_hardware_model(const std::filesystem::path& directory,
                         const gameboy::HardwareModel model) {
    auto settings = load_app_settings(directory);
    settings.hardware_model = model;
    write_portable_settings(directory, settings);
}
