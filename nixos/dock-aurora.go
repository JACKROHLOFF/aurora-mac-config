// Additions to nwg-dock-hyprland, built into it by desktop.nix.
//
//   - Sharp icons at 2x: icons stay icons, not pictures made at one size.
//   - ChatGPT / Codex open on Wayland, the same way as from the App Library.
//   - "Close all windows" closes them in one go and the Dock catches up at once.
package main

import (
	"fmt"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/diamondburned/gotk4/pkg/gio/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v3"
)

// Keep the icon source alive. GTK resolves it again if the output scale
// changes. A pixbuf rendered at 44 px cannot supply 88 px of detail at 2x.
func auroraIcon(name string, size int) *gtk.Image {
	if name == "" || size < 1 {
		return nil
	}
	var image *gtk.Image
	if filepath.IsAbs(name) && pathExists(name) {
		image = gtk.NewImageFromGIcon(gio.NewFileIcon(gio.NewFileForPath(name)), int(gtk.IconSizeMenu))
	} else if theme := gtk.IconThemeGetDefault(); theme != nil && theme.HasIcon(name) {
		image = gtk.NewImageFromIconName(name, int(gtk.IconSizeMenu))
	} else {
		return nil // keep the Dock's own fallback lookup and missing icon
	}
	image.SetPixelSize(size)
	return image
}

// Launch through the same desktop entry as the App Library. Only known IDs
// are routed; every other command stays exactly as the desktop file has it.
func auroraExec(path, original string) string {
	id := filepath.Base(path)
	switch strings.ToLower(id) {
	case "chatgpt.desktop", "chatgpt-desktop.desktop", "com.openai.chatgpt.desktop",
		"codex.desktop", "codex-desktop.desktop", "com.openai.codex.desktop":
		return "aurora-desktop retina " + id
	}
	return original
}

// One request to Hyprland closes every window, sent off the Dock's main
// thread, so the menu closes straight away.
func auroraCloseAll(instances []client) {
	var lua []string
	for _, instance := range instances {
		lua = append(lua, fmt.Sprintf("hl.dispatch(hl.dsp.window.close({ window = 'address:%s' }))", instance.Address))
	}
	if len(lua) == 0 {
		return
	}
	go func() {
		if _, err := hyprctl("eval " + strings.Join(lua, "; ")); err != nil {
			for _, instance := range instances {
				closeWindow(instance.Address)
			}
		}
	}()
}

// The Dock only redrew when the active window changed, so a closed app's
// icon could linger. Windows opening or closing now redraw it too, once,
// after a burst of them settles.
var (
	auroraRefreshMu    sync.Mutex
	auroraRefreshTimer *time.Timer
)

func auroraRefreshSoon(refresh func(bool)) {
	auroraRefreshMu.Lock()
	defer auroraRefreshMu.Unlock()
	if auroraRefreshTimer != nil {
		auroraRefreshTimer.Stop()
	}
	auroraRefreshTimer = time.AfterFunc(60*time.Millisecond, func() {
		if listClients() == nil {
			refresh(true)
		}
	})
}
