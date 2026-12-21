# Decides when each beat goes out (used live by kicksync.py and offline by chain_test.py, so the test checks the
# real thing). Every beat the tracker produces (tr.onext, audio time) is sent exactly once: predicted beats early by
# the lead, beats of an instant start (already heard) at once.
class Sender:
	def __init__(self, tr):
		self.tr = tr
		self.generation = getattr(tr, "generation", 0)
		self.sent_a = None  # last grid decision, including skips
		self.last_flash = None  # only actual sends

	def due(self, now, off, lead):
		"""now / off in wall seconds (off = wall clock minus audio time). Returns (target wall time, beat audio time)
		of the next beat to send, or None when there is nothing new to send.
		AUDIO STALLS (2026-12-08, measured live: about every 25 s Windows hands the audio over ~1 s late, then all at
		once): the grid was always right, but beats waited for the late audio (a skip) and then went out in a burst
		when it arrived (a double kick). Now: (1) a beat is never sent late - more than 50 ms past its time it is
		dropped; (2) while the audio is stalled and the kick was running, the grid keeps going on its own (flywheel),
		for at most 1.2 seconds of missing input."""
		if off is None:
			return None
		tr = self.tr
		generation = getattr(tr, "generation", 0)
		if generation != self.generation:
			# Decisions to skip on the old grid must not mute the first recovered hit.
			self.sent_a = self.last_flash
			self.generation = generation
		P = tr.period
		if tr.quiet_s >= 0.10:
			tr.outbox.clear()
			return None
		pattern = getattr(tr, 'pattern', None)
		a = pattern.next if pattern is not None else None
		if a is not None and not tr.outbox:
			if self.last_flash is not None and a - self.last_flash < .10:
				return None
			target = a + off - lead
			if now > target + .05 or now - off - tr.t > .12:
				return None
			return target, a
		if tr.outbox:                                              # instant-start beats: only the newest (no burst)
			while len(tr.outbox) > 1:
				tr.outbox.pop(0)
			a = tr.outbox[0]
			# Instant hits are observed, not predicted. Age them from capture.
			# Compare only with emitted flashes so a vetoed grid slot can restart.
			if self.last_flash is not None and a - self.last_flash < min(0.20, 0.60 * P):
				tr.outbox.pop(0)
				return None
			if now > a + off + 0.08:                        # heard far too late (a stall): drop, don't flash late
				tr.outbox.pop(0)
				return None
			return a + off - lead, a
		lag = now - off - tr.t
		if lag > 1.2:
			return None
		stalled = lag > 0.12                        # audio is behind real time
		fly = False
		a = tr.onext
		if stalled and tr.locked and tr.streak >= 1 and self.sent_a is not None:
			a = self.sent_a + P
			while a + off - lead < now - 0.05:
				a += P
			fly = True
		if a is None:
			return None
		gap = 0.6 * P if getattr(tr, "_tracking", tr.locked) else 0.2
		if self.sent_a is not None and a - self.sent_a < gap:     # this beat was already sent
			return None
		target = a + off - lead
		if now < target - 0.006:                                  # not due yet (decided at sending time)
			return target, a
		if now > target + 0.05:                                   # too late: never fire a beat late
			self.sent_a = a
			return None
		if not fly and not tr.kick_before(a):                     # no kick on the previous beat: no beat
			self.sent_a = a                                       # (skip this one; the next is checked again)
			return None
		return target, a

	def mark(self, a):
		self.last_flash = a
		self.sent_a = a
		if self.tr.outbox and self.tr.outbox[0] == a:
			self.tr.outbox.pop(0)


class ClockSync:
	"""Wall clock minus audio time, i.e. when a moment of the music actually played. Each audio block gives
	(arrival time - audio time) = that plus how long the block waited in buffers; the smallest value over the last
	few seconds is the least-buffered one. A moving window (not an all-time minimum) means that after a pause in the
	audio stream (USB / driver hiccup: the audio clock falls behind) it is right again within WINDOW seconds,
	instead of beats going out late from then on."""
	WINDOW = 3.0

	def __init__(self):
		self.hist = []                  # (arrival time, offset)
		self.off = None

	def update(self, arrived, audio_t):
		o = arrived - audio_t
		self.hist.append((arrived, o))
		while self.hist and self.hist[0][0] < arrived - self.WINDOW:
			self.hist.pop(0)
		self.off = min(v for _, v in self.hist)
		return self.off


class GapFill:
	"""Audio lost between the player and the computer (USB / Windows audio engine: chunks of 15-40 ms, not reported as
	an error) makes the music seem to jump early and run fast. It shows as blocks arriving later than their sample
	count says: for WIN seconds every block arrives at least MIN later than the clock offset (ClockSync) expects. Then
	that much audio is put back (a copy of the last few ms, so no silence step looks like a hit), and the kick times
	line up with what is heard again. Short stalls (blocks late, then catching up) aren't filled: they don't last WIN."""
	# WIN 1.0 s (was 0.25, 2026-11-12): on a busy laptop Windows hands audio over late in bursts that last a few hundred
	# ms; with 0.25 s those were 'filled' as lost audio (320 fills in 3 min live, 0 real overflows) and the beat drifted.
	# Real loss keeps the blocks late for good, so it is still filled, ~1 s after it happens.
	WIN, MIN, MAX = 1.0, 0.008, 0.10

	def __init__(self, sr, ch=2):
		import numpy as np
		self.np, self.sr = np, sr
		self.ring = np.zeros((int(0.2 * sr), ch), np.float32)
		self.recent = []                # (arrival time, offset) of the last WIN seconds
		self.filled = 0.0               # total seconds put back

	ENABLED = False   # 2026-11-18: off. On the test device every "gap" it filled was a late delivery, never lost audio (0 real
	                  # overflows in every log; idle test: 0.0 % samples missing) - the fake audio it inserted made the beat jump.
	def check(self, arrived, audio_end, sync):
		if not self.ENABLED:
			return None
		"""Before feeding a block: arrived = its arrival (wall) time, audio_end = audio time at its end, sync = the
		ClockSync. Returns the samples to feed first (lost audio), or None."""
		o = arrived - audio_end
		self.recent.append((arrived, o))
		while self.recent and self.recent[0][0] < arrived - self.WIN - 0.05:
			self.recent.pop(0)
		if sync.off is None or not sync.hist or arrived - sync.hist[0][0] < 1.0 or self.recent[0][0] > arrived - self.WIN:
			return None
		lost = min(v for _, v in self.recent) - sync.off
		if not self.MIN < lost <= self.MAX:
			return None
		n = int(round(lost * self.sr))
		self.recent = [(t, v - n / self.sr) for t, v in self.recent]
		self.filled += n / self.sr
		return self.ring[-n:].copy()

	def push(self, b):
		"""After feeding: keep the last 0.2 s of audio (b: (n, ch) block)."""
		n = len(b)
		if n >= len(self.ring):
			self.ring[:] = b[-len(self.ring):]
		else:
			self.ring[:-n] = self.ring[n:]
			self.ring[-n:] = b
