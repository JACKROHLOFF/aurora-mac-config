# Day one: from the text login to your Hyprland desktop

Do this after Aurora NixOS Minimal is installed and you've created your account. Keep this page open on your phone.

Type each command exactly, then press Return. When `sudo` asks for a password, type your Linux password. Nothing shows while you type it; that's normal.

## 1. Log in and get online

Log in at the text screen. If the text is tiny, double its size:

```bash
sudo setfont -d
```

Aurora copies the Wi-Fi networks saved in macOS, so you may already be online. Check:

```bash
ping -c 3 github.com
```

If you don't see lines with `time=`, connect with this menu: choose **Activate a connection**, pick your network, type the password, then **Back** and **Quit**.

```bash
sudo nmtui
```

## 2. Set it up with one line

```bash
curl -fsSL https://raw.githubusercontent.com/JACKROHLOFF/aurora-mac-config/main/setup.sh | bash
```

This downloads the config to `~/aurora-mac-config` and applies it **until the next restart**, so a restart returns to the saved generation. The configuration files persist. It asks for your password. The first time it downloads a lot and can take 10 to 30 minutes.

**If it ends with an error:** take a photo of the last lines on the screen and send it to Claude in the Claude app on your phone. Most first-time errors are a single wrong name, quick to fix. Running the same line again later picks up the fix.

## 3. Start your desktop

When it says `Applied`, log out:

```bash
exit
```

Log in again on the same screen. Hyprland starts, with the bar along the top beside the notch.

**If the screen stays black or Hyprland closes:** press **Ctrl+Option+F2** (if nothing happens, hold **fn** too) for a second text screen, log in there, and try `sudo chvt 1` to return. If the temporary desktop failed, restart to return to the saved generation. See [recovery](RECOVERY.md) for restoring files.

```bash
sudo reboot
```

## 4. Start Claude Code

Press **⌘ Return** to open a terminal, then:

```bash
claude
```

Choose to sign in with your Claude account. Chrome opens on the sign-in page. If it doesn't, press `c` in Claude Code to copy the link, open Chrome with **⌘ B**, and paste the link with **Ctrl+V**. After you sign in, Claude Code says `Login successful`.

If `claude` crashes right away with a memory or page-size error, start it this way:

```bash
userpages 4k claude
```

## 5. Keep it

Once you're happy, make it the default at every startup:

```bash
cd ~/aurora-mac-config && ./apply.sh switch
```

## 6. Add your fingerprint

Touch ID already works for `sudo`. Add a finger and follow the prompts:

```bash
fprintd-enroll
```

## From now on

Open a terminal, go to the config, and ask Claude for changes:

```bash
cd ~/aurora-mac-config && claude
```

Claude edits the files and asks you to run `./apply.sh` to try a change, then `./apply.sh switch` to keep it.

If a kept change goes wrong, undo it:

```bash
sudo nixos-rebuild switch --rollback
```
