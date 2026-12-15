"""Checks for retina.wayland_exec; the package build runs them (no desktop needed)."""

from aurora.retina import FLAG, wayland_exec

CASES = [
    ("chatgpt %U", f"chatgpt {FLAG} %U"),
    ('"/opt/Codex App/codex" --ozone-platform=x11 %F', f'"/opt/Codex App/codex" {FLAG} %F'),
    ("codex --force-device-scale-factor=1", f"codex {FLAG}"),
    ("codex --ozone-platform-hint=auto %U", f"codex {FLAG} %U"),
    ("flatpak run com.openai.Codex @@u %U @@", f"flatpak run com.openai.Codex {FLAG} @@u %U @@"),
    ("sh -c 'codex --debug'", "sh -c 'codex --debug'"),
    ("codex --ozone-platform x11", "codex --ozone-platform x11"),
]

for original, expected in CASES:
    assert wayland_exec(original) == expected, (original, wayland_exec(original))
    assert wayland_exec(expected) == expected, ("twice", expected, wayland_exec(expected))
print(f"retina: {len(CASES)} checks passed")
