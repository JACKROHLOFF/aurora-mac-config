# The Codex desktop app (OpenAI's "ChatGPT" Linux app).
#
# OpenAI ships it for Linux only as a Debian/Ubuntu package (.deb), and NixOS
# has no apt, so this unpacks the official arm64 .deb and points it at
# NixOS's copies of the libraries it needs. It isn't open source; unfree.nix
# allows it.
#
# The download link always points at the newest version, so the hash changes
# when OpenAI releases an update and the build then fails with the new hash.
# To update: copy the new hash from that error into `hash` below, and the new
# version number (from the .deb's control file) into `version`.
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
  gdk-pixbuf,
  glib,
  gtk3,
  libdrm,
  libgbm,
  libglvnd,
  libnotify,
  libusb1,
  libxkbcommon,
  nspr,
  nss,
  openssl,
  pango,
  systemd,
  tpm2-tss,
  vulkan-loader,
  xdg-utils,
  libx11,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxrandr,
  libxcb,
}:

stdenv.mkDerivation {
  pname = "codex-desktop";
  version = "26.1212.32238";

  src = fetchurl {
    url = "https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_arm64.deb";
    hash = "sha256-nC7SVHzr/ECLXk4ez1fmM0EXERomrY22JWQUiwyMhvI=";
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
    gdk-pixbuf
    glib
    gtk3
    libdrm
    libgbm
    libnotify
    libusb1
    libxkbcommon
    nspr
    nss
    openssl
    pango
    stdenv.cc.cc.lib
    tpm2-tss
    libx11
    libxcomposite
    libxdamage
    libxext
    libxfixes
    libxrandr
    libxcb
  ];

  # The two Qt helper libraries are optional (they only add Qt file dialogs
  # and theming), so a missing Qt isn't an error.
  autoPatchelfIgnoreMissingDeps = [ "libQt5*" "libQt6*" ];

  # Loaded while running, not linked: GPU drivers, udev, notifications.
  runtimeDependencies = [ libglvnd vulkan-loader (lib.getLib systemd) libnotify ];

  unpackPhase = "dpkg-deb --fsys-tarfile $src | tar -x --no-same-permissions --no-same-owner";

  installPhase = ''
    runHook preInstall
    mkdir -p $out/bin $out/lib
    cp -r usr/lib/chatgpt $out/lib/
    cp -r usr/share $out/
    # Chromium's setuid sandbox helper can't be setuid in the Nix store;
    # Electron falls back to the kernel's user-namespace sandbox instead.
    rm -f $out/lib/chatgpt/chrome-sandbox
    runHook postInstall
  '';

  postFixup = ''
    makeWrapper $out/lib/chatgpt/codex-launcher $out/bin/codex-desktop \
      "''${gappsWrapperArgs[@]}" \
      --prefix PATH : ${lib.makeBinPath [ xdg-utils ]} \
      --prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath [ libglvnd vulkan-loader ]} \
      --add-flags "--ozone-platform-hint=auto"
    substituteInPlace $out/share/applications/chatgpt.desktop \
      --replace-quiet "Exec=chatgpt" "Exec=$out/bin/codex-desktop"
  '';

  meta = {
    description = "Codex desktop app from OpenAI";
    homepage = "https://developers.openai.com/codex/app";
    license = lib.licenses.unfree;
    platforms = [ "aarch64-linux" ];
    mainProgram = "codex-desktop";
  };
}
