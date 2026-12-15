# PoppyOS: the system's name, its logo, and the boot screens.
#
# Everything here is a setting on top of Aurora, never a change to Aurora's
# own files, so Aurora's updates keep applying underneath. Aurora is MIT
# licensed; About keeps a "Built on Aurora" credit.
#
# The logo files are in branding/, traced from the owner's poppy drawing
# (poppy-drawing-original.png): poppy-logo.svg (the orange poppy; every icon
# and the boot logo are made from it), poppy-logo.png (the same, 1024 px) and
# poppy-glyph.svg (one colour, for the menu bar).
{ config, lib, pkgs, ... }:
let
  version = "1.0";

  # Every size of the logo the system needs, made from the two source files.
  branding = pkgs.runCommand "poppyos-branding" {
    nativeBuildInputs = [ pkgs.imagemagick pkgs.librsvg ];
  } ''
    svg=${./branding/poppy-logo.svg}
    logo=${./branding/poppy-logo.png}
    # Icons are drawn from the vector file at each size, so small ones stay sharp.
    for s in 16 22 24 32 48 64 96 128 256 512; do
      install -d $out/share/icons/hicolor/''${s}x''${s}/apps
      rsvg-convert -w $s -h $s $svg -o $out/share/icons/hicolor/''${s}x''${s}/apps/poppyos.png
    done
    install -Dm644 $svg $out/share/icons/hicolor/scalable/apps/poppyos.svg
    install -Dm644 ${./branding/poppy-glyph.svg} $out/share/poppyos/poppy-glyph.svg
    install -Dm644 $svg $out/share/poppyos/poppy-logo.svg
    install -Dm644 $logo $out/share/poppyos/poppy-logo.png

    # The boot logo. aura (the bootloader) draws it on black from the moment
    # the Mac starts; the splash then draws the same picture in the same place.
    # The splash copies are made the way aura's build makes its own (resize to
    # 256, flatten on black, resize), so the two match pixel for pixel.
    b=$out/share/poppyos/boot
    install -d $b
    magick $logo -resize 256x256 $b/logo-256.png
    magick $b/logo-256.png -resize 256x256 custom_256.png
    for size in 128 256; do
      magick custom_256.png -background black -alpha remove -alpha off \
        -resize ''${size}x''${size} -gravity center -extent ''${size}x''${size} -depth 8 $b/splash-$size.png
    done
    # No second logo at the bottom of the splash.
    magick -size 1x1 xc:none $b/blank.png
  '';
in
{
  # --- The name ---------------------------------------------------------------
  # /etc/os-release, which About, the boot menu and system tools read.
  system.nixos = {
    distroName = "PoppyOS";
    distroId = "poppyos";
    vendorName = "PoppyOS";
    vendorId = "poppyos";
    extraOSReleaseArgs = {
      VERSION = version;
      VERSION_ID = version;
      VERSION_CODENAME = "superbloom";
      PRETTY_NAME = "PoppyOS ${version}";
      CPE_NAME = "cpe:/o:poppyos:poppyos:${version}";
      LOGO = "poppyos";
      ANSI_COLOR = "0;38;2;250;179;135";
    };
  };

  # The text screens (Ctrl+Alt+F2 and up) greet you by the same name.
  services.getty.greetingLine = "Welcome to PoppyOS";
  services.getty.helpLine = lib.mkForce "";

  environment.systemPackages = [ branding ];
  environment.pathsToLink = [ "/share/poppyos" ];

  # --- Boot -------------------------------------------------------------------
  # The poppy from power-on: in the bootloader (aura, Stage 2 on the EFI
  # partition; a new one is tried once and kept only after a good boot), then
  # on the splash and the disk password screen.
  boot.m1n1CustomLogo = "${branding}/share/poppyos/boot/logo-256.png";

  # Aurora's splash theme, with the poppy instead of the Aurora logo and no
  # NixOS logo at the bottom. Its placement code stays Aurora's. mkAfter:
  # Aurora's own package list is applied after ours otherwise, and would
  # put its theme back.
  boot.plymouth.enable = true;
  boot.plymouth.logo = "${branding}/share/poppyos/boot/blank.png";
  nixpkgs.overlays = lib.mkAfter [
    (final: prev: {
      plymouth-theme-aurora = prev.plymouth-theme-aurora.overrideAttrs (old: {
        postInstall = (old.postInstall or "") + ''
          d=$out/share/plymouth/themes/aurora
          install -m644 ${branding}/share/poppyos/boot/splash-128.png $d/aurora-logo-128.png
          install -m644 ${branding}/share/poppyos/boot/splash-256.png $d/aurora-logo-256.png
          sed -i -e 's/^Name=Aurora$/Name=PoppyOS/' \
            -e 's/^Description=.*/Description=The PoppyOS boot screen/' $d/aurora.plymouth
        '';
      });
    })
  ];
}
