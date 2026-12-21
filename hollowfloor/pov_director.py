"""Beat director for first-person POV episodes: the writer gives story beats, this lays out the camera, people and sound.

An episode with "beats" (instead of hand-set "lines" + "pov" keys) is compiled in two passes:
  1. lines(ep): the spoken lines with their gaps (silent beats take known time), so they can be voiced;
  2. stage(ep, timeline): with the real voiced timings, the walk path, head turns, flinches, who stands where, the
     hand, and the sound cues, all in seconds.
Beats (a beat without "do" is a line: {"who", "mood", "say"}):
  arrive                      flashlight on, start walking (walking goes on through lines until something stops it)
  walk {secs}                 silent walking, glancing at things on both sides
  stop {secs}                 stop walking
  glance {side, secs}         a quick look left/right/back
  sound {name, side, secs}    a noise: you flinch, stop, and look toward it
  meet {who, side, secs}      someone steps out into your light while you look away (a scare hit), then you talk
  clock {time}                the story clock jumps
  appear {who, on}            the monster shows far behind them on that spoken word and runs at you
  flee {secs}                 they grab your hand, you turn and run
  taken {who, by}             he catches them (a scare hit); your hand is empty
  look_hand {secs}            you look down at your empty hand
  look_back {secs}            you look back: he stands there holding them
Part 2 starts where Part 1 ended (you by the way out, he holds them a few steps away):
  resume {who, by}            that picture, as the first beat
  pull {secs}                 you rush in and pull them free (a scare hit); they're your partner again
  turn                        turn around (toward the way out)
  doors {open, secs}          you reach the way out: open = burst through into light; shut = locked, it rattles
  caught {by, secs}           he lunges and catches you (a scare hit, red)
  black {secs}                the light goes out; lines can still be heard in the dark
  flicker {secs, what, out}   the hall lamps (what: "lamps", default) or your flashlight ("light") stutter and buzz;
                              out: true = the lamps die for good. The lamps also glitch when the monster appears, strobe
                              while he closes in (he only moves while they are off) and die when he takes someone.
"""
import random

# monster faces and builds render/pov/pov.js can make (MONSTER_FORMS / MONSTER_BODIES there)
MONSTER_FORMS = {"grin": "a long melted black grin with teeth and hollow glowing pin-point eyes",
                 "blank": "no face at all: smooth skin with one seam down the middle",
                 "eyes": "seven small glowing eyes scattered over the face and no mouth",
                 "hollow": "a long black mouth hanging open that never closes, pin-point eyes"}
MONSTER_BODIES = {"tall": "very tall and thin, arms past its knees", "hunched": "huge, broad and bent forward, arms hanging to the floor"}

# What each place kind (render/pov/pov.js museum + places.js) shows, in plain words. ONLY these things exist there.
PLACES = {
    "museum": ("a long hall of wax figures on plinths behind ropes, both sides",
               "a long abandoned WAX MUSEUM hall at night: life-size wax figures on plinths behind red velvet ropes on both sides, "
               "a red carpet runner, tiled floor, green walls, old brass wall lamps, dust sheets, cobwebs, night windows, a dark far end",
               "one of the wax figures come alive"),
    "hospital": ("a long pale-green hospital ward corridor, gurneys and curtains along both walls",
                 "a closed hospital ward corridor at night: pale green walls, a checked floor, empty gurneys with sheets and hanging "
                 "curtains along both walls, long ceiling light panels, a dark doorway marked WARD C at the far end",
                 "a tall grey night orderly who should not be there"),
    "subway": ("a long empty underground platform: white tiled walls, a row of pillars, benches, a yellow edge line",
               "an empty underground train platform after the last train: white tiled walls, a row of pillars, wooden benches, "
               "faded route maps, a yellow edge line, ceiling lights, a black tunnel mouth marked PLATFORM 4 at the far end",
               "the last conductor, a tall figure in a dark uniform"),
    "motel": ("a narrow motel hallway: patterned carpet, numbered room doors on both sides, wall lamps",
              "the upstairs hallway of an old roadside motel at night: a red patterned carpet, numbered room doors (20-40) on both "
              "sides, brass wall lamps, a dark doorway at the far end",
              "the night clerk, a tall figure in a faded bellhop jacket"),
    "school": ("a school corridor at night: lockers and classroom doors on both sides",
               "a high-school corridor at night: rows of red and blue lockers, numbered classroom doors, a checked floor, ceiling "
               "light panels, a dark doorway marked GYM at the far end",
               "the janitor, a tall figure in grey overalls"),
}

SECS = {"arrive": 1.3, "walk": 3.0, "stop": 0.8, "glance": 1.4, "sound": 2.6, "meet": 2.0, "clock": 0.0, "appear": 0.0,
        "flee": 4.5, "taken": 0.8, "look_hand": 1.4, "look_back": 1.6, "pause": 1.0,
        "resume": 1.0, "pull": 2.0, "turn": 0.7, "doors": 1.6, "caught": 1.2, "black": 1.5, "flicker": 1.6}
SIDE = {"left": -1, "right": 1}
WALK, RUN, DOORS = 1.3, 4.3, 1.2  # m/s walking, m/s running, z of the way out


SOUNDS = {"thump", "knock", "knock_hollow", "door_creak", "door_slam", "floor_creak", "glass_knock", "window", "boom"}
LIKE = {"scrape": "floor_creak", "drag": "floor_creak", "dragging": "floor_creak", "creak": "floor_creak", "step": "floor_creak",
        "footsteps": "floor_creak", "rumble": "boom", "low_rumble": "boom", "crash": "boom", "bang": "door_slam", "slam": "door_slam",
        "tap": "glass_knock", "tapping": "glass_knock", "scratch": "glass_knock", "thud": "thump", "door": "door_creak"}


def sound_name(name):
    """A noise the sound library has: the writer's word, or the nearest one we have (scrape -> floor_creak)."""
    n = str(name or "thump").lower().replace(" ", "_")
    return n if n in SOUNDS else LIKE.get(n, next((v for k, v in LIKE.items() if k in n), "thump"))


def screen(ep):
    """What the viewer sees before each spoken line, in plain words: for checking that every line fits the picture."""
    you, place = ep.get("you"), ep.get("place", {}).get("name", "the hall")
    kind = ep.get("place", {}).get("kind", "museum")
    state = {"with": None, "at": "right in front of you", "held": None, "monster": "not seen yet", "moving": "standing", "dark": False, "facing": "down the hall",
             "lamps": "a few old lamps glow dimly; one keeps buzzing and dipping"}
    out = []
    did = []  # silent beats since the last line, so the editor sees the action between two lines
    NAMES = {"flee": "you ran", "taken": "the monster grabbed {who} and every lamp died", "appear": "the monster appeared", "meet": "you met {who}",
             "pull": "you rushed back to the monster and pulled them free of its grip", "turn": "you turned your back on it and ran for the way out", "look_back": "you stopped and looked back",
             "resume": "Part 2 picks up the moment Part 1 ended: you near the way out, looking back at the monster holding them", "walk": "you walked", "flicker": "the lights flickered", "doors": "you reached the exit doors", "caught": "the monster caught you"}
    for b in ep.get("beats", []):
        d = b.get("do")
        if d in NAMES:
            did.append(NAMES[d].format(who=b.get("who", "them")))
        if d is None:
            with_ = f"{state['with']} is {state['at']}" if state["with"] else "nobody is with you"
            held = f"; the monster is holding {state['held']} by the shoulder" if state["held"] else ""
            pic = state["dark"] if state["dark"] else f"{place} ({PLACES.get(kind, PLACES['museum'])[0]}): you are {state['moving']}, facing {state['facing']}; the lamps: {state['lamps']}; {with_}{held}; the monster: {state['monster']}"
            out.append({"see": pic, "who": b.get("who"), "say": b.get("say", ""), **({"just_happened": ", ".join(did)} if did else {})})
            did = []
            if state["lamps"].startswith("flickering"):  # a flicker is over after the line that reacts to it
                state["lamps"] = "a few old lamps glow dimly; one keeps buzzing and dipping"
            state["lamps"] = state["lamps"].replace("; your flashlight just stuttered", "")
            continue
        if d in ("arrive", "walk"):
            state["moving"] = "walking slowly with your flashlight"
        elif d in ("stop", "sound", "meet"):
            state["moving"] = "standing still"
        if d == "meet":
            state["with"], state["at"] = b.get("who"), "right in front of you"
        elif d == "appear":
            state["monster"] = "far down the hall, running at you"
        elif d == "flee":
            state["moving"], state["facing"], state["at"] = "running for the way out" + (", alone" if not state["with"] else ""), "the way out", "beside you, holding your hand"
        elif d == "taken":
            state["held"], state["with"], state["monster"] = b.get("who"), None, "has caught them"
            state["lamps"] = "dead: only your flashlight lights anything"
        elif d == "flicker":
            if b.get("what") == "light":
                state["lamps"] = state["lamps"].split(";")[0] + "; your flashlight just stuttered"
            else:
                state["lamps"] = "dead: only your flashlight lights anything" if b.get("out") else "flickering, buzzing on and off"
        elif d == "look_back":
            state["moving"], state["facing"], state["monster"] = "standing still near the way out, looking back", "him", "a few steps away, staring at you"
        elif d == "resume":
            state.update(held=b.get("who"), monster="a few steps away, staring at you", moving="standing still near the way out, looking back", facing="him",
                         lamps="dead: only your flashlight lights anything")
        elif d == "pull":
            state.update(**{"with": state["held"], "held": None, "at": "beside you, holding your hand", "moving": "standing right in front of the monster",
                            "monster": "right in front of you, reaching for you both"})
        elif d == "turn":
            state.update(facing="the way out", moving="running for the way out", monster="right behind you, chasing (you can't see it now)")
        elif d == "doors":
            if b.get("open", True):
                state["dark"] = "the screen is black: you got out through the exit doors (only voices)"
            else:
                state["moving"], state["facing"] = "with your back against the locked doors", "back down the hall, your light on the monster"
        elif d == "caught":
            state["dark"] = "the screen is black: the monster caught you (only voices)"
        elif d == "black":
            state["dark"] = state["dark"] or "the screen is black (only voices)"
    return out


def _secs(b):
    return float(b.get("secs", SECS.get(b["do"], 0)))  # unknown beats are the gate's to report


def lines(ep):
    """Pass 1: the spoken lines, each with the silent time before it."""
    out, gap, first = [], 0.0, True
    for b in ep["beats"]:
        if "do" in b:
            gap += _secs(b)
            continue
        ln = {k: b[k] for k in ("who", "mood", "say") if k in b}
        ln.update({"at": round(max(0.6, gap), 2)} if first else {"gap": round(max(0.15, gap + b.get("gap", 0.25)), 2)})
        out.append(ln)
        gap, first = 0.0, False
    return out


class _Cam:
    def __init__(self):
        self.walk, self.look, self.moving = [[0.0, 0, 2.3]], [[0.0, 0, 4]], None  # moving: (t0, z0, speed)
        self.yaw, self.pitch, self.heading = 0, 4, 0

    def z(self, t):
        if not self.moving:
            return self.walk[-1][2]
        t0, z0, v = self.moving
        return round(min(z0 + v * (t - t0), 2.45), 3)  # the doors are at z 3

    def go(self, t, v):
        if self.moving and self.moving[2] == v:
            return
        z = self.z(t)
        self.walk.append([round(t, 3), 0, z])
        self.moving = (t, z, v) if v else None

    def stop(self, t):
        if self.moving:
            z = self.z(t)
            self.walk.append([round(t, 3), 0, z])
            self.moving = None

    def turn(self, t, yaw, pitch=None, dur=0.45):
        t = max(t, self.look[-1][0])
        self.look.append([round(t, 3), self.yaw, self.pitch])
        self.yaw, self.pitch = yaw, self.pitch if pitch is None else pitch
        self.look.append([round(t + dur, 3), self.yaw, self.pitch])


def stage(ep, timeline):
    """Pass 2: everything in seconds, from the voiced line timings. Returns (pov, sound, overlay)."""
    rng = random.Random(ep.get("salt", 0))
    cam, beats, place = _Cam(), ep["beats"], ep.get("place", {})
    pov = {"lamps": [[0, 1]], "beam": [[0, 0]], "fx": [], "jolts": [], "leftHand": [[0, "none"]], "stage": {}, "moves": [], "faces": [], "grabs": [],
           "reach": {}, "fear": {}, "shake": [[0, 0.05]]}
    cues, clock = [], [[0, place.get("name", ""), place.get("time", "")]]
    t, li, partner, pos, walk_from = 0.0, 0, None, {}, None
    monster, pending_face, last_say, held = None, None, None, None

    def stutter(key, t0, t1, end=1, zaps=True):  # quick on/off steps from t0 to t1, then `end`; a zap each time it catches
        k, on = t0, 0
        while k < t1:
            pov[key].append([round(k, 3), on if key == "beam" else (0.15 if not on else 1)])
            if on and zaps and key == "lamps":
                cues.append({"name": "lamp_zap", "t": round(k, 3), "gain": 0.35})
            k += rng.uniform(0.06, 0.12) if on else rng.uniform(0.05, 0.22)
            on = 1 - on
        pov[key].append([round(t1, 3), end])
        if key == "lamps":
            cues.append({"name": "lamp_hum", "t": round(t0, 3), "gain": 0.45})
        else:
            cues.append({"name": "flashlight_click", "t": round(t0, 3), "gain": 0.5})

    def glances(t0, t1):  # looking at things while walking: alternate sides, now and then
        s = rng.choice([-1, 1])
        k = t0 + 0.8
        while k + 2.0 < t1:
            cam.turn(k, cam.heading + s * rng.randint(22, 32), -5, 0.55)
            cam.turn(k + 1.4, cam.heading, -4, 0.5)
            s, k = -s, k + rng.uniform(2.8, 3.8)

    def halt(at):
        nonlocal walk_from
        if cam.moving and cam.moving[2] == WALK:
            glances(walk_from, at)
        cam.stop(at)
        walk_from = None

    def walk(at):
        nonlocal walk_from
        if not cam.moving:
            cam.go(at, -WALK)
            walk_from = at

    for n, b in enumerate(beats):
        d = b.get("do")
        if d is None:  # a line
            ln = timeline[li]
            if pending_face and ln["who"] == pending_face:
                pov["faces"].append({"who": pending_face, "t": round(ln["t0"] - 0.15, 3), "face": "cam"})
                pending_face = None
            if b["who"] == "monster" or (monster and b["who"] == monster):
                cues.append({"name": "swell", "t": round(ln["t0"] - 0.4, 3), "gain": 0.4})
            if partner and not cam.moving:  # talking face to face: the head drifts a little
                cam.turn(ln["t0"] + 0.3, cam.heading + rng.choice([-3, -2, 2, 3]), rng.choice([0, 1, 2]), 0.6)
            last_say, t, li = (b["who"], ln["t0"]), ln["t1"], li + 1
            continue
        s = _secs(b)
        if d == "arrive":
            pov["beam"].append([round(t + 0.55, 3), 1])
            cues.append({"name": "flashlight_click", "t": round(t + 0.55, 3), "gain": 0.6})
            walk(t + 0.9)
        elif d == "walk":
            walk(t)
        elif d == "stop":
            halt(t + 0.3)
        elif d == "pause":
            pass
        elif d == "glance":
            yaw = 150 if b.get("side") == "back" else SIDE.get(b.get("side"), 1) * b.get("deg", 30)
            cam.turn(t, cam.heading + yaw, -2, 0.45)
            cam.turn(t + s - 0.5, cam.heading, -3, 0.45)
        elif d == "sound":
            yaw = {"behind": 150, "ahead": 0}.get(b.get("side"), SIDE.get(b.get("side"), 1) * 40)
            cues.append({"name": sound_name(b.get("name")), "t": round(t + 0.3, 3), "gain": b.get("gain", 0.6), "pitch": b.get("pitch", 0.8)})
            pov["jolts"].append(round(t + 0.35, 3))
            halt(t + 0.7)
            cam.turn(t + 0.55, cam.heading + yaw, -3, 0.45)
            cam.turn(t + s - 0.5, cam.heading, -3, 0.5)
        elif d == "meet":
            who, side = b["who"], SIDE.get(b.get("side"), -1)
            halt(t + 0.6)
            zc = cam.z(t + 0.6)
            pov["stage"][who] = {"at": [side * 1.9, round(zc - 2.2, 2)], "hide": [[0, 1], [round(t + 0.25, 3), 0]]}
            pov["moves"].append({"who": who, "t0": round(t + 0.3, 3), "t1": round(t + 1.05, 3), "to": [-0.12, round(zc - 1.45, 2)]})
            pov["faces"].append({"who": who, "t": round(t + 1.05, 3), "face": "cam"})
            cam.turn(t + 0.45, -side * 33, -5, 0.43)
            cam.turn(t + 0.88, 0, 1, 0.34)  # turn back: there she is
            hit = round(t + 1.22, 3)
            pov["jolts"].append(hit)
            cues += [{"name": "boom", "t": hit, "gain": 0.9, "hit": True}, {"name": "gasp", "t": round(hit + 0.13, 3), "gain": 0.4}]
            cam.walk += [[hit, 0, zc], [round(hit + 0.4, 3), 0, round(zc + 0.25, 3)]]  # a step back
            pov["shake"].append([hit, 0.12])
            pov["fear"][who] = b.get("fear", 0.95)
            partner, pos[who] = who, (-0.12, zc - 1.45)
        elif d == "resume":  # Part 1's last picture: you by the way out, looking at him holding them
            who, by = b["who"], b["by"]
            cam.walk[0] = [0.0, 0, DOORS]
            cam.look[0] = [0.0, 0, 7]
            cam.yaw, cam.pitch = 0, 7
            pov["beam"] = [[0, 1]]
            pov["lamps"] = [[0, 0]]  # the lamps died when he took them
            pov["stage"][by] = {"at": [0.35, round(DOORS - 3.6, 2)]}
            pov["stage"][who] = {"at": [0.0, round(DOORS - 3.2, 2)]}
            pov["grabs"].append({"who": who, "by": by, "t": 0})
            pov["fear"][who] = 0.95
            pov["shake"] = [[0, 0.2]]
            monster, pos[by], pos[who] = by, (0.35, DOORS - 3.6, 0.0), (0.0, DOORS - 3.2)
            held = who
        elif d == "pull":  # rush in, grab their hand, pull them free
            who = b.get("who", held)
            cam.go(t, -2.6)
            cam.turn(t, 0, -2, 0.3)
            pov["reach"][who] = round(t + 0.3, 3)
            hit = round(t + 0.75, 3)
            cam.stop(hit)
            for g in pov["grabs"]:
                if g["who"] == who and "until" not in g:
                    g["until"] = hit
            pov["leftHand"].append([round(hit, 3), "held"])
            pov["jolts"].append(hit)
            cues += [{"name": "door_slam", "t": hit, "gain": 0.8, "hit": True}, {"name": "gasp", "t": round(hit + 0.1, 3), "gain": 0.45}]
            zc = cam.z(hit)
            pov["moves"].append({"who": who, "t0": hit, "t1": round(hit + 0.5, 3), "to": [-0.4, round(zc - 1.2, 2)]})
            mx, mz, tm = pos[monster]
            pov["moves"].append({"who": monster, "t0": hit, "t1": round(hit + 0.4, 3), "to": [mx + 0.2, round(mz - 0.5, 2)], "facing": "cam"})
            pos[monster] = (mx + 0.2, mz - 0.5, hit + 0.4)
            partner, pos[who], held = who, (-0.4, zc - 1.2), None
            pos["pulled"] = True
        elif d == "turn":
            cam.heading += 180
            cam.turn(t, cam.heading, -3, 0.45)
        elif d == "doors":
            halt(t + 0.2) if cam.moving and cam.moving[2] == -WALK else cam.stop(t + 0.2)
            if monster and "pulled" in pos:  # behind you he is still coming
                mx, mz, tm = pos[monster]
                pov["moves"].append({"who": monster, "t0": round(max(tm, t), 3), "t1": round(t + s + 2.5, 3), "to": [0.5, round(cam.z(t) - 1.6, 2)]})
                pos[monster] = (0.5, cam.z(t) - 1.6, t + s + 2.5)
            if b.get("open", True):
                cues.append({"name": "door_open", "t": round(t + 0.3, 3), "gain": 0.7})
                pov["fx"] += [{"type": "flash", "t": round(t + 0.35, 3), "dur": 0.8}, {"type": "black", "t": round(t + 0.9, 3), "dur": 1.2}]
            else:
                cues += [{"name": "door_shut", "t": round(t + 0.3, 3), "gain": 0.8}, {"name": "knock", "t": round(t + 0.8, 3), "gain": 0.6}]
                pov["jolts"] += [round(t + 0.3, 3), round(t + 0.8, 3)]
                cam.heading += 180  # back to the doors: you spin round and put the light on him (never a dark door for the rest)
                cam.turn(t + s - 0.3, cam.heading, 4, 0.5)
        elif d == "caught":  # he lunges at you
            by = b.get("by", monster)
            cam.stop(t)
            if cam.heading % 360:  # he is behind you: you spin round into him
                cam.heading += 180
            cam.turn(t, cam.heading, 6, 0.35)
            mx, mz, tm = pos[by]
            pov["moves"].append({"who": by, "t0": round(max(tm, t - 0.6), 3), "t1": round(t + 0.45, 3), "to": [0.1, round(cam.z(t) - 0.75, 2)], "run": True, "facing": "cam"})
            hit = round(t + 0.45, 3)
            pov["jolts"].append(hit)
            pov["fx"] += [{"type": "red", "t": hit, "dur": 0.9}, {"type": "black", "t": round(hit + 0.6, 3), "dur": 0.5}]
            cues += [{"name": "timpani", "t": hit, "gain": 0.9, "hit": True}, {"name": "gasp", "t": round(hit + 0.05, 3), "gain": 0.6, "pitch": 1.1}]
            pov["shake"].append([hit, 0.35])
        elif d == "black":
            pov["fx"].append({"type": "black", "t": round(t, 3), "dur": 0.6})
        elif d == "flicker":
            if b.get("what") == "light":
                stutter("beam", t + 0.1, t + s - 0.2, 1)
                pov["jolts"].append(round(t + 0.15, 3))
            else:
                out = bool(b.get("out"))
                stutter("lamps", t + 0.1, t + s - (0.5 if out else 0.2), 0 if out else 1)
                if out:
                    cues.append({"name": "lamps_die", "t": round(t + s - 0.6, 3), "gain": 0.6})
        elif d == "clock":
            clock.append([round(t, 3), place.get("name", ""), b["time"]])
        elif d == "appear":
            who, word = b["who"], b["on"].lower()
            hits = [w["t0"] for ln in timeline for w in ln["words"] if "".join(ch for ch in w["w"].lower() if ch.isalnum() or ch == "'") == word]
            ta = round(min([h for h in hits if h >= t - 6] or hits or [t]), 3)
            px, pz = pos.get(partner, (0, cam.z(t) - 1.5))
            mz = round(pz - 20, 2)
            pov["stage"][who] = {"at": [0.9, mz], "hide": [[0, 1], [ta, 0]]}
            pov["lamps"] += [[round(ta - 0.6, 3), 0.15], [round(ta - 0.15, 3), 1]]  # one slow dip, and when the lights come back he is there
            cues += [{"name": "lamp_hum", "t": round(ta - 0.6, 3), "gain": 0.45}, {"name": "lamp_zap", "t": round(ta - 0.15, 3), "gain": 0.35}]
            monster = who
            pos[who] = (0.9, mz, ta)
            pov["shake"].append([ta, 0.2])
            if partner:
                pov["faces"].append({"who": partner, "t": round(ta + 0.1, 3), "face": 3.14})
                pending_face = partner
        elif d == "flee":
            if partner and last_say and last_say[0] == partner:
                pov["leftHand"].append([round(last_say[1] + 0.05, 3), "held"])
                pov["reach"][partner] = round(last_say[1], 3)
            elif partner:
                pov["leftHand"].append([round(t + 0.05, 3), "held"])
            halt(t + 0.15)
            if cam.heading % 360 == 0:
                cam.heading += 180
            cam.turn(t + 0.15, cam.heading, -2, 0.4)
            cues.append({"name": "whoosh_heavy", "t": round(t + 0.1, 3), "gain": 0.5})
            run_time = s + sum(_secs(x) for x in beats[n + 1:] if x.get("do") in ("taken", "look_hand")) + 0.5
            z0 = cam.z(t + 0.15)
            cam.walk.append([round(t + 0.15, 3), 0, z0])  # hold still until the turn, then run
            v = max(2.5, min(RUN, (DOORS - z0 - 0.85) / max(1.0, run_time - 0.6)))  # z() stops you at the doors
            cam.walk.append([round(t + 0.75, 3), 0, round(z0 + 0.85, 3)])
            cam.moving = (t + 0.75, z0 + 0.85, v)
            if monster and held is None and len(pos.get(monster, ())) == 3 and pos[monster][2] > 0 and "pulled" in pos:  # he comes after you
                mx, mz, tm = pos[monster]
                pov["moves"].append({"who": monster, "t0": round(max(tm, t + 0.5), 3), "t1": round(t + s + 0.6, 3), "to": [0.6, round(cam.z(t + s) - 2.2, 2)], "run": True})
                pos[monster] = (0.6, cam.z(t + s) - 2.2, t + s + 0.6)
            if partner:
                pov["moves"].append({"who": partner, "t0": round(t + 0.4, 3), "t1": round(t + s, 3),
                                     "to": [-0.4, round(cam.z(t + s) - 3.6, 2)], "run": True, "ease": False})
                pos[partner] = (-0.4, cam.z(t + s) - 3.6)
        elif d == "taken":
            who, by = b.get("who", partner), b.get("by", monster)
            px, pz = pos[who]
            mx, mz, ta = pos[by]
            n_j = max(2, min(3, int((t - ta) / 1.4)))  # he only moves in the dark: the lamps drop out, and each time he is closer
            pov["moves"].append({"who": by, "t0": ta, "t1": round(t, 3), "to": [0.9, round(pz - 0.7, 2)], "jumps": n_j})
            for j in range(1, n_j + 1):
                tj = ta + (t - ta) * j / n_j
                pov["lamps"] += [[round(tj - 0.45, 3), 0.05], [round(tj + 0.35, 3), 1]] if j < n_j else [[round(tj - 0.45, 3), 0]]  # long soft dips (renderer fades them)
                cues += [{"name": "lamp_zap", "t": round(tj + 0.1, 3), "gain": 0.3}, {"name": "wax_creak", "t": round(tj - 0.12, 3), "gain": 0.55}]
            cues.append({"name": "lamps_die", "t": round(t - 0.3, 3), "gain": 0.5})
            pov["grabs"].append({"who": who, "by": by, "t": round(t, 3)})
            pov["jolts"].append(round(t, 3))
            pov["leftHand"] += [[round(t, 3), "none"], [round(t + 0.55, 3), "empty"]]
            cues += [{"name": "timpani", "t": round(t, 3), "gain": 0.85, "hit": True}, {"name": "gasp", "t": round(t + 0.05, 3), "gain": 0.5, "pitch": 1.15},
                     {"name": "heartbeat", "t": round(t + 0.6, 3), "gain": 0.5}]
            pos[by] = (0.9, pz - 0.7, t)
            partner = None
        elif d == "look_hand":
            cam.turn(t, cam.heading, -40, 0.4)
            cam.turn(t + s - 0.4, cam.heading, -4, 0.4)
            pov["leftHand"].append([round(t + s, 3), "none"])
        elif d == "look_back":
            cam.heading += 180
            cam.turn(t, cam.heading - 8, 2, 0.55)
            cam.stop(t + 0.6)
            if monster:
                mx, mz, tm = pos[monster]
                pov["moves"].append({"who": monster, "t0": round(tm, 3), "t1": round(t + s + 1.0, 3), "to": [0.35, round(cam.z(t + 0.6) - 3.6, 2)], "facing": "cam"})
            cam.turn(t + s, cam.heading, 7, 2.5)
        t += s
    if cam.moving:
        halt(t)
    end = timeline[-1]["t1"] if timeline else t
    cam.walk.append([round(max(end, t) + 30, 3), 0, cam.walk[-1][2]])
    pov["walk"], pov["look"] = cam.walk, sorted(cam.look, key=lambda k: k[0])
    far = min([v[1] for v in (s["at"] for s in pov["stage"].values())] + [w[2] for w in cam.walk])
    pov["setOpts"] = {"length": max(50, int(-far) + 6)}
    pov["set"] = place.get("kind", "museum")
    pov["jolts"] = sorted(pov["jolts"])
    pov["lamps"] = sorted(pov["lamps"], key=lambda k: k[0])
    sound = {"beds": place.get("beds", ["bed_room"]), "surface": place.get("surface", "step_tile"), "step_gain": 0.3, "cues": cues}
    overlay = {"clock": clock}
    if ep.get("choice"):
        overlay["choice"] = ep["choice"]
    if ep.get("endCard"):
        overlay["endCard"] = ep["endCard"]
    return pov, sound, overlay
