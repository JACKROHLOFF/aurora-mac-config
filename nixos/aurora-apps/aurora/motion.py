"""Frame-clock motion for Aurora surfaces. Times are seconds, distances are normalized."""

import math


def scale(settings):
    return {"slow": 1.45, "normal": 1.0, "fast": 0.68}.get(settings["motion"]["speed"], 1.0)


def duration(settings, ms):
    return round(ms * scale(settings)) if settings["motion"]["enabled"] else 0


def opacity(progress):
    # One curve in both directions, with zero slope at invisible and opaque.
    x = max(0.0, min(1.0, progress / 0.74))
    return x * x * (3 - 2 * x)


def advance(value, velocity, target, dt, omega, ratio):
    """Exact unit-mass damped oscillator, including nonzero incoming velocity.

    omega is the natural angular frequency, ratio is damping / critical damping.
    Use elapsed time so missed frames and changing refresh rates do not slow it.
    """
    x = value - target
    decay = omega * ratio
    envelope = math.exp(-decay * dt)
    if ratio == 1:
        c, s = 1.0, dt
    else:
        frequency = omega * math.sqrt(1 - ratio * ratio)
        c = math.cos(frequency * dt)
        s = math.sin(frequency * dt) / frequency
    return (target + envelope * (x * c + (velocity + decay * x) * s),
            envelope * (velocity * c - (decay * velocity + omega * omega * x) * s))


class Spring:
    """One GTK tick per moving surface. Retargeting preserves position and velocity."""

    def __init__(self, widget, update, done=None, value=0.0):
        self.widget = widget
        self.update = update
        self.done = done
        self.value = self.target = value
        self.velocity = 0.0
        self.tick = None

    def move(self, target, profile, settings):
        omega, self.ratio = profile
        self.omega = omega / scale(settings)
        self.target = target
        if not settings["motion"]["enabled"] or (self.value == target and not self.velocity):
            self.stop()
            self._finish()
        elif self.tick is None:
            clock = self.widget.get_frame_clock()
            self.last = clock.get_frame_time() if clock else None
            self.tick = self.widget.add_tick_callback(self._frame)

    def stop(self):
        if self.tick is not None:
            self.widget.remove_tick_callback(self.tick)
            self.tick = None
        self.velocity = 0.0

    def _frame(self, _widget, clock):
        now = clock.get_frame_time()
        dt = max(0, now - self.last) / 1_000_000 if self.last is not None else 0
        self.last = now
        self.value, self.velocity = advance(self.value, self.velocity, self.target,
                                             dt, self.omega, self.ratio)
        # A disappearing surface can release input as soon as it's invisible.
        # A visible one must settle exactly on the pixel grid.
        if ((self.done and self.target == 0 and self.value <= 0.035 and self.velocity <= 0)
                or (abs(self.value - self.target) < 0.001 and abs(self.velocity) < 0.05)):
            self.tick = None
            self._finish()
            return False
        self.update(self.value)
        return True

    def _finish(self):
        self.value = self.target
        self.velocity = 0.0
        self.update(self.value)
        if self.done:
            self.done()
