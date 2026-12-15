# Aurora's own desktop pieces, written in Python with GTK 4 and libadwaita:
#
#   aurora-desktop   starts, stops and refreshes the desktop's parts from settings.json
#   aurora-settings  the Settings app
#   aurora-launchpad the Launchpad app grid
{
  lib,
  python3Packages,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  libadwaita,
}:
python3Packages.buildPythonApplication {
  pname = "aurora-apps";
  version = "0.2.0";
  pyproject = true;
  src = ./.;

  build-system = [ python3Packages.setuptools ];
  dependencies = [ python3Packages.pygobject3 ];

  nativeBuildInputs = [
    wrapGAppsHook4
    gobject-introspection
  ];
  buildInputs = [
    gtk4
    libadwaita
  ];

  # One wrapper, not two: GTK's settings go into the Python wrapper.
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
  '';

  postInstall = ''
    install -Dm644 -t $out/share/applications data/*.desktop
  '';

  # The apps need a running desktop to test; the build checks they import.
  pythonImportsCheck = [ "aurora.core" "aurora.generate" "aurora.desktop" ];

  meta.mainProgram = "aurora-desktop";
}
