# Aurora's own desktop pieces, written in Python with GTK 4 and libadwaita:
#
#   aurora-desktop   starts, stops and refreshes the desktop's parts from settings.json
#   aurora-settings  the Settings app
#   aurora-launchpad      the App Library, popping up from the Dock
#   aurora-icons          files on the desktop, like macOS
#   aurora-controlcenter  Control Center and the  menu, popping out of the menu bar
{
  lib,
  python3Packages,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  gtk4-layer-shell,
  libadwaita,
}:
python3Packages.buildPythonApplication {
  pname = "aurora-apps";
  version = "0.3.0";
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
    gtk4-layer-shell
    libadwaita
  ];

  # One wrapper, not two: GTK's settings go into the Python wrapper.
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
    # Popups are layer-shell surfaces; the library has to load before Wayland
    # does. ui.py removes it again so apps opened from here don't inherit it.
    makeWrapperArgs+=(--set LD_PRELOAD "${gtk4-layer-shell}/lib/libgtk4-layer-shell.so")
  '';

  postInstall = ''
    install -Dm644 -t $out/share/applications data/*.desktop
  '';

  # The apps need a running desktop to test; the build checks they import,
  # and runs the checks in tests/ that need no desktop.
  pythonImportsCheck = [ "aurora.core" "aurora.generate" "aurora.desktop" "aurora.doctor" "aurora.retina" "aurora.deskfiles" ];
  checkPhase = ''
    runHook preCheck
    export PYTHONPATH=$out/${python3Packages.python.sitePackages}''${PYTHONPATH:+:$PYTHONPATH}
    ${python3Packages.python.interpreter} tests/check_retina.py
    ${python3Packages.python.interpreter} tests/check_deskfiles.py
    ${python3Packages.python.interpreter} tests/check_battery.py
    ${python3Packages.python.interpreter} tests/check_desktop.py
    ${python3Packages.python.interpreter} tests/check_doctor.py
    ${python3Packages.python.interpreter} tests/check_login.py
    ${python3Packages.python.interpreter} tests/check_preferences.py
    runHook postCheck
  '';

  meta.mainProgram = "aurora-desktop";
}
