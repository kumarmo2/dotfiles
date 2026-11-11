# Stillwave picker

A DMS launcher plugin that lists videos from a configurable directory as searchable image tiles. Select one to run `~/.local/bin/stillwave set-video -- <path>`. Stillwave's existing runner must be active for playback.

## Install

Requires DMS, Python 3, `ffmpeg`, and Stillwave. Keep this directory in the dotfiles checkout and link only this plugin into DMS; do not replace the DMS configuration directory:

```sh
mkdir -p ~/.config/dms/plugins
ln -s ~/dotfiles/dms/plugins/StillwavePicker ~/.config/dms/plugins/StillwavePicker
dms ipc call plugin-scan scan
dms ipc call plugins enable stillwavePicker
```

If DMS has not yet discovered the plugin, wait briefly after scanning and enable it in Settings → Plugins. Under the Stillwave Picker plugin settings, use **Choose folder** to select the wallpaper directory. **Use default** restores `~/dev/kumarmo2/wallpaper-engine-zig/dbz`. The Hyprland shortcut is **Super+Shift+Space**; it runs `dms ipc call launcher toggleQuery '!stillwave'`. You can also type `!stillwave` in the regular launcher. If you change the plugin trigger in DMS settings, update the shortcut too.

If the settings page says there are no configurable settings after changing the manifest, run `dms ipc call plugin-scan rescan stillwavePicker`. If DMS cannot load a newly added settings file, restart the DMS user service (`systemctl --user restart dms.service`).

## How it works

`StillwavePicker.qml` reads the directory from plugin settings and passes it as the catalog's first argument. `catalog.py` immediately streams the video list, then uses FFmpeg to create missing static thumbnails and streams updates. Thumbnails live under `${XDG_CACHE_HOME:-~/.cache}/stillwave-picker/`; their keys include the video path, size, and modification time. Old thumbnails can be deleted safely. Failed thumbnail generation leaves the video selectable with a generic icon and logs the error to DMS.

The first scan can take a while; subsequent scans reuse cached thumbnails. The plugin rescans when searched after ten seconds, including when reopened. Thumbnail generation and video switching do not invoke a shell, so paths with spaces are passed safely.

To test the catalog logic:

```sh
python3 -m unittest discover -s ~/dotfiles/dms/plugins/StillwavePicker -p 'test_*.py' -v
```

## TODO

- Replace `catalog.py` with a Zig program, preserving the directory argument, streamed JSON entries, and thumbnail caching, so the picker no longer depends on Python.
