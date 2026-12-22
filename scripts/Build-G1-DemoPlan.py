"""Print the reproducible G1 demo plan; no FL interaction or file writes."""

import json


def demo_plan():
    chords = [(57, 60, 64), (53, 57, 60), (55, 60, 64), (55, 59, 62)]
    roots = [45, 41, 48, 43]
    melody = [[72, 76, 79, 76], [77, 76, 72, 69], [76, 79, 76, 72], [74, 71, 67, 71]]

    def note(pitch, time, length, velocity, color):
        return dict(
            pitch=pitch,
            time_ticks=time,
            length_ticks=length,
            velocity=velocity,
            pan=0.5,
            color=color,
            muted=False,
        )

    patterns = []
    for index, title in enumerate(("Intro", "Main", "Variation", "Outro")):
        keys, bass, steps = [], [], [False] * 64
        for bar in range(4):
            offset = bar * 384
            chord = chords[bar]
            chord_velocity = [0.38, 0.44, 0.46, 0.36 - bar * 0.04][index]
            keys.extend(note(p, offset, 384, chord_velocity, 2) for p in chord)
            if index in (1, 2):
                pitches = melody[bar] if index == 1 else list(reversed(melody[bar]))
                keys.extend(
                    note(p, offset + beat * 96, 72, 0.62 if beat % 2 == 0 else 0.54, 5)
                    for beat, p in enumerate(pitches)
                )
            elif index == 3:
                keys.append(note(melody[bar][-1], offset + 192, 144, 0.40 - bar * 0.04, 5))
            pulse = (0, 8) if index == 0 else (0, 4, 8, 12)
            if index == 2:
                pulse = (0, 4, 8, 10, 12, 14) if bar % 2 else (0, 4, 8, 12)
            if index == 3:
                pulse = (0, 8) if bar < 2 else (0,)
            for step in pulse:
                steps[bar * 16 + step] = True
            rhythm = range(0, 384, 48) if index in (1, 2) else (0, 192)
            for i, tick in enumerate(rhythm):
                pitch = roots[bar] + (12 if index == 2 and i in (3, 7) else 0)
                bass.append(
                    note(
                        pitch,
                        offset + tick,
                        36 if index in (1, 2) else 120,
                        0.58 if index in (1, 2) else 0.42,
                        1,
                    )
                )
        patterns.append(
            {
                "slot": 10 + index,
                "name": "G " + title,
                "bars": 4,
                "parts": [
                    {"role": "kick", "steps": steps},
                    {"role": "bass", "notes": bass},
                    {"role": "keys", "notes": keys},
                ],
            }
        )
    return {
        "label": "phase-g-demo",
        "tempo_bpm": 120.0,
        "ppq": 96,
        "voices": [
            {
                "role": "kick",
                "channel": 0,
                "name": "E Kick",
                "mixer": 1,
                "mixer_name": "Insert 1",
                "volume": 0.5,
                "pan": 0.0,
            },
            {
                "role": "bass",
                "channel": 1,
                "name": "E Bass",
                "mixer": 2,
                "mixer_name": "Insert 2",
                "volume": 0.25,
                "pan": 0.0,
            },
            {
                "role": "keys",
                "channel": 2,
                "name": "E Piano",
                "mixer": 17,
                "mixer_name": "MCP Extra - Mở rộng",
                "volume": 0.42,
                "pan": 0.1,
            },
        ],
        "patterns": patterns,
        "sections": [
            {
                "name": title,
                "purpose": purpose,
                "pattern": 10 + index,
                "repeats": 1,
                "playlist_track": 1,
            }
            for index, (title, purpose) in enumerate(
                zip(
                    ("Intro", "Main", "Variation", "Outro"), ("intro", "main", "variation", "outro")
                )
            )
        ],
    }


if __name__ == "__main__":
    print(json.dumps(demo_plan(), ensure_ascii=True, indent=2))
