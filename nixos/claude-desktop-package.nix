# The Claude desktop app (chat, Cowork and Claude Code in one window).
#
# Anthropic ships it for Linux only as a Debian/Ubuntu package (.deb), and
# NixOS has no apt, so this unpacks the official arm64 .deb and points it at
# NixOS's copies of the libraries it needs. It isn't open source; unfree.nix
# allows it.
#
# To update: find the newest version in
#   https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/main/binary-arm64/Packages
# and change `version` and `hash` (the SHA256 line there, as hex).
{
  lib,
  stdenv,
  fetchurl,
  dpkg,
  autoPatchelfHook,
  makeWrapper,
  wrapGAppsHook3,
  alsa-lib,
  at-spi2-atk,
  at-spi2-core,
  cairo,
  cups,
  dbus,
  expat,
  glib,
  gtk3,
  libcap_ng,
  libdrm,
  libgbm,
  libglvnd,
  libnotify,
  libseccomp,
  libsecret,
  libuuid,
  libxkbcommon,
  nspr,
  nss,
  pango,
  pipewire,
  systemd,
  xdg-utils,
  libx11,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxrandr,
  libxtst,
  libxcb,
  libxshmfence,
}:

stdenv.mkDerivation rec {
  pname = "claude-desktop";
  version = "19.28495.1";

  src = fetchurl {
    url = "https://downloads.claude.ai/claude-desktop/apt/stable/pool/main/c/claude-desktop/claude-desktop_${version}_arm64.deb";
    hash = "sha256:a86f623df99609d518b9bb9faa5b306c3af6e7f6aaf6708650a7d3ce5b52224b";
  };

  nativeBuildInputs = [ dpkg autoPatchelfHook makeWrapper wrapGAppsHook3 ];
  dontWrapGApps = true; # wrapped once, below, together with our own flags

  buildInputs = [
    alsa-lib
    at-spi2-atk
    at-spi2-core
    cairo
    cups
    dbus
    expat
    glib
    gtk3
    libcap_ng
    libdrm
    libgbm
    libnotify
    libseccomp
    libsecret
    libuuid
    libxkbcommon
    nspr
    nss
    pango
    pipewire
    stdenv.cc.cc.lib
    libx11
    libxcomposite
    libxdamage
    libxext
    libxfixes
    libxrandr
    libxtst
    libxcb
    libxshmfence
  ];

  # Loaded while running, not linked: GPU drivers, udev, notifications.
  runtimeDependencies = [ libglvnd (lib.getLib systemd) libnotify libsecret ];

  unpackPhase = "dpkg-deb --fsys-tarfile $src | tar -x --no-same-permissions --no-same-owner";

  installPhase = ''
    runHook preInstall
    mkdir -p $out/bin $out/lib
    cp -r usr/lib/claude-desktop $out/lib/
    cp -r usr/share $out/
    # Chromium's setuid sandbox helper can't be setuid in the Nix store;
    # Electron falls back to the kernel's user-namespace sandbox instead.
    rm -f $out/lib/claude-desktop/chrome-sandbox
    runHook postInstall
  '';

  postFixup = ''
    makeWrapper $out/lib/claude-desktop/claude-desktop $out/bin/claude-desktop \
      "''${gappsWrapperArgs[@]}" \
      --prefix PATH : ${lib.makeBinPath [ xdg-utils ]} \
      --prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath [ libglvnd libsecret ]} \
      --add-flags "--ozone-platform-hint=auto --enable-wayland-ime" \
      --add-flags "--password-store=gnome-libsecret"
    substituteInPlace $out/share/applications/com.anthropic.Claude.desktop \
      --replace-quiet "Exec=claude-desktop" "Exec=$out/bin/claude-desktop"
  '';

  meta = {
    description = "Claude desktop app: chat, Cowork and Claude Code";
    homepage = "https://claude.ai";
    license = lib.licenses.unfree;
    platforms = [ "aarch64-linux" ];
    mainProgram = "claude-desktop";
  };
}
