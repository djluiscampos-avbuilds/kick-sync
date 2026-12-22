<p align="center">
  <img src="assets/kick-sync.png" width="420" alt="Kick Sync by DJ Luis Campos — a cyan kick waveform over a violet vinyl disc">
</p>

# Kick Sync 1.3 RC1 — Free kick triggers for DJs and VJs

**Use the kick drum in a live mix to drive your visuals.** Kick Sync is a free, open-source Python tool by DJ Luis Campos. It listens to your mixer or audio interface and sends `/beat` triggers over OSC. No manual BPM entry or MIDI clock required.

- **For DJs** — Use the included TouchDesigner receiver to make your logo pulse or light up a scene.
- **For VJs** — Route triggers to your own OSC setup and adjust the timing to compensate for display latency.

[Download the source ZIP](https://github.com/djluiscampos-avbuilds/kick-sync/archive/refs/heads/master.zip) · [Installation](#install) · [TouchDesigner setup](#touchdesigner)

## Timing and limits

The original phase tracker schedules steady kicks early to compensate for display latency.
A repeated uneven kick pattern can take over after two matching cycles, or three for short two-hit patterns.
During a transition, the sender can also react to an attack that resembles a recently confirmed kick.
A newly heard hit cannot receive predictive lead. The first unexpected change can still cause an extra or missed flash.
The tracker uses timing information internally. No manual BPM or genre setting is required.

The lock indicator drops after 2.6 seconds without supporting grid or pattern evidence.
The tracker can reacquire from fresh kicks. After 12 seconds without support it discards the stale grid.
Audio and attack shapes stay in memory during normal operation. The optional recording command writes a WAV only when explicitly requested.

## Install

From the extracted source directory with Python 3.9 or later, run the following command.

    python -m pip install .

## Use

Your DJ player, mixer or controller must reach the computer as an audio input (most players' USB port does this, or
use a sound card input).

```bash
kick-sync --list                 # see your audio inputs
kick-sync --device "XDJ" --lead 90    # example for a display with 90 ms compensation
```

Antivirus warning about `kick-sync.exe`? That file is the small launcher pip creates for every Python command
(it is new and unsigned, so some antivirus programs flag it). You can skip it and run the same program with
`python -m kick_sync --device "XDJ"` (any option works the same way).

Leave its window open during the set. It shows the tempo and whether it's locked. In that window (Windows):
`]` / `[` move all beats 5 ms later / earlier until the visuals hit on the kick for your setup (remembered), `0` puts
that back to 60 ms, `r` forgets the grid and locks fresh on the next kicks.

Options: `--host` / `--port` (OSC target, default `127.0.0.1:7400`), `--lead` (ms), `--record FILE SECONDS`
(record your input, to test with your own music).

## OSC messages

| Address  | Arguments                                   | When                                  |
|----------|---------------------------------------------|---------------------------------------|
| `/beat`  | `int n` (beat count), `float bpm`, `float t` | when triggered                         |
| `/state` | `float bpm`, `int locked`                   | 4 times a second (program is alive)   |

## TouchDesigner

Run [`touchdesigner/kick_sync_receiver.py`](touchdesigner/kick_sync_receiver.py) once in the Textport:

```python
exec(open(r'C:/path/to/kick-sync/touchdesigner/kick_sync_receiver.py').read())
```

It creates `/project1/kick_sync`. Link anything to its CHOP:

- `op('/project1/kick_sync/beat')['pulse']`: 1 on each beat, falling to 0. One knob sets the pulse length for
  everything: `op('/project1/kick_sync').store('decay', 5.0)`
- also `beat` (count), `bar` (0-3), `bpm`, `locked`
- in shaders: pass `op('/project1/kick_sync').fetch('age')` (seconds since the beat) and use `exp(-age * k)`

Tip: start it automatically when your project opens (an Execute DAT `onStart` that launches `kick-sync` with
`subprocess.Popen`). Remove TouchDesigner's `PYTHON*` variables from the environment you pass, or the system Python
will load TouchDesigner's libraries and crash.

## Tests


```bash
python -m unittest discover -s tests
python tests/scenario_test.py 125 147
```

## License

MIT. See [LICENSE](LICENSE).
