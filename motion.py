"""Unit-mass spring, sampled on the GTK frame clock. Stop at first arrival."""


class Spring:
    def __init__(self, stiffness=260, damping=26):
        self.k, self.c = stiffness, damping
        self.x = self.velocity = 0.0
        self.target = 1.0

    def step(self, seconds, motion=True):
        dt = min(seconds, 0.08)
        if not motion:
            self.x, self.velocity = self.target, 0
        while dt > 0 and self.x != self.target:
            h = min(dt, 1 / 240)
            delta = self.target - self.x
            self.velocity += (self.k * delta - self.c * self.velocity) * h
            self.x += self.velocity * h
            if (self.target - self.x) * delta <= 0 or abs(
                self.target - self.x
            ) < 0.0005:
                self.x, self.velocity = self.target, 0
            dt -= h
        return self.x


def spring(reader, widget, apply, canvas=False):
    from ui import Gtk

    s = Spring(140, 20) if canvas else Spring()
    settings = Gtk.Settings.get_default()
    last = None

    def tick(_, clock):
        nonlocal last
        now = clock.get_frame_time() if clock else 0
        dt = (now - last) / 1e6 if last else 0
        last = now
        enabled = reader.motion and settings.get_property("gtk-enable-animations")
        apply(s.step(dt, enabled))
        return s.x != s.target

    if tick(widget, None):
        on_frames(widget, tick)


def on_frames(widget, tick):
    """End interrupted animations too: detached widgets get no next frame."""

    def cancel(target):
        target.remove_tick_callback(token)
        target.disconnect(handler)

    def frame(target, clock):
        if tick(target, clock):
            return True
        if target.handler_is_connected(handler):
            target.disconnect(handler)
        return False

    handler = widget.connect("unrealize", cancel)
    token = widget.add_tick_callback(frame)
