# AntiGem Pets

Animated pets for [AntiGem](https://github.com/SantoshKurmi/antigem)'s floating pet. Every pet here appears in the app's
**Pet Store** (Settings → Pets → Pet Store): tap **Get** and it is ready, tap **Update** when a new version is out.

A pet is a *pet pack*: a `pack.json` and a few sprite sheets. It reacts to what your AI agents are doing (thinking,
working, waiting for you, done, failed), to taps and drags, and it can live over other apps. Packs here use the same
format as dsh-Go, so they work there too.

## Pets

<!-- pets:start -->
| | Pet | What it is | By | Licence |
|---|---|---|---|---|
| <img src="pets/capy/preview.png" width="64"> | **Capy** 🦫<br>`capy` 1.0.0 | A very calm capybara with sleepy, content eyes. Nothing rattles it: it types slowly, finishes everything, and relaxes in a steaming little hot-spring tub with a towel on its head. | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
| <img src="pets/hoot/preview.png" width="64"> | **Hoot** 🦉<br>`hoot` 1.0.0 | A small scholarly owl in round glasses. Reads every line, takes notes and reviews your code, then spins its head all the way round when it's proud of the work. | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
| <img src="pets/inky/preview.png" width="64"> | **Inky** 🐙<br>`inky` 1.0.0 | A small, friendly octopus with freckles who codes with many arms at once, juggles tiny screens and puffs a cute ink cloud when it's excited. Loves shrimp! | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
| <img src="pets/nibble/preview.png" width="64"> | **Nibble** 🐹<br>`nibble` 1.0.0 | An energetic golden hamster with chubby cheeks that puff up when stuffed. Always busy, always nibbling, and happiest when sprinting in its tiny wheel. | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
| <img src="pets/pip/preview.png" width="64"> | **Pip** 🐧<br>`pip` 1.0.0 | A round, fluffy penguin chick that waddles across your screen, types with tiny flippers and does a belly slide when it's happy. Feed it a fish! | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
| <img src="pets/sprout/preview.png" width="64"> | **Sprout** 🌱<br>`sprout` 1.0.0 | A little seedling living in a terracotta pot. Its two leaves show how it feels: perky when happy, folded when sleepy, wilted when something breaks. Water it and watch it bloom! | [AntiGem](https://github.com/SantoshKurmi) | CC-BY-4.0 |
<!-- pets:end -->

## Get a pet

1. In AntiGem open **Settings → Pets → Pet Store**.
2. Tap **Get** on a pet. It downloads once, then it is yours, offline too.
3. Tap **Use** (or pick it in Settings → Pets).

**Installed** lists what you have, **Updates** the pets with a newer version here. Pets from other repositories: in the
store tap **Add source** and paste a GitHub link (`https://github.com/<user>/<repo>`).

---

## Make your own pet

You need: pictures of your pet doing things, and two small JSON files. Three ways to get the pictures:

| Way | Best for |
|---|---|
| **Ask an AI in AntiGem** (Settings → Pets → *Make one with AI*, or any agent with the *Pets* MCP turned on) | Pixel art or simple vector pets in minutes. Then **Export** on the pet's page gives you a zip. |
| **Draw frames** in any app (Aseprite, Krita, Procreate, Inkscape, Blender…) or with code (SVG) | Full control. Export each frame as a PNG. |
| **An existing pack** (dsh-Go `pack.json` + sheets) | Bring a pack you made elsewhere. |

### 1. The folder

```
pets/<id>/                 id: lowercase letters, digits and dashes, e.g. "sunny-otter"
├─ store.json              what the store shows (name, version, description, authors, licence)
├─ preview.png             the store picture (made for you from the first idle frame if missing; ≤ 512 px)
├─ pack/                   the pet itself: pack.json + sheets (what gets downloaded)
└─ src/                    optional: your sources (frames, build.json, scripts, .aseprite, .kra…)
```

`dist/<id>.zip` and `index.json` are made by `tools/build.py`. Don't edit them by hand.

### 2. store.json

```json
{
  "id": "sunny-otter",
  "name": "Sunny",
  "version": "1.0.0",
  "description": "A cheerful sea otter who floats on its back and juggles shells while your agents work.",
  "authors": [{ "name": "Your Name", "github": "your-github-name" }],
  "license": "CC-BY-4.0",
  "tags": ["otter", "cute", "smooth"],
  "emoji": "🦦"
}
```

| Field | |
|---|---|
| `version` | `1.0.0`, `1.1.0`… **Raise it with every change** you want people to get as an update. |
| `license` | One of `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`. |
| `description` | One or two sentences, at most 300 characters. |
| `tags` | Up to 8 short words. |
| `min_app` | Optional: the oldest AntiGem version it needs, e.g. `2.1.0`. |

### 3. The pack

**From frames (easiest):** put PNG frames in `src/frames/<animation>/` (every frame the same size, transparent around
the pet, the pet standing at the same place in every frame) and describe them in `src/build.json`:

```json
{
  "scale": 3,
  "pixel_art": false,
  "fps": 8,
  "animations": {
    "idle":         { "frames": "frames/idle", "fps": 6 },
    "thinking":     { "frames": "frames/thinking" },
    "working":      { "frames": "frames/working", "fps": 10 },
    "notification": { "frames": "frames/notification" },
    "attention":    { "frames": "frames/attention" },
    "error":        { "frames": "frames/error" },
    "sleeping":     { "frames": "frames/sleeping", "fps": 2 },
    "waking":       { "frames": "frames/waking", "loop": false },
    "tapLeft":      { "frames": "frames/tapLeft", "loop": false },
    "tapRight":     { "frames": "frames/tapRight", "loop": false },
    "tickle":       { "frames": "frames/tickle", "loop": false },
    "drag":         { "frames": "frames/drag" },
    "walk":         { "frames": "frames/walk" }
  },
  "antigem": {
    "emoji": "🦦",
    "treat": "🐚",
    "lines": { "hello": ["Hi there!"], "done": ["All done!"], "waiting": ["{chat} needs you!"] }
  }
}
```

then run

```sh
python3 tools/frames_to_pack.py pets/<id>
```

It writes `pack/` (one sheet per animation, identical frames stored once) and measures the body box and feet line from
the first idle frame. `scale` is picture pixels per art pixel (frames drawn 3× bigger than your art grid: 3). Pixel art
drawn at 1×: `"scale": 1` and it is shown with sharp whole pixels.

**From an AntiGem export or a dsh-Go pack:** unzip it into `pets/<id>/pack/` and make sure `pack.json`'s `id` is the
folder name.

### 4. What to draw

Only **idle** is required; anything missing borrows a similar animation (then idle). The more you draw, the more
alive your pet feels.

| Animation (state) | Shown when |
|---|---|
| `idle` | nothing runs (holds still after a while; plays `idlePool` extras now and then) |
| `thinking` | an agent is thinking |
| `working` | tools run / the answer streams (add `tiers` for 2 and 3+ running chats) |
| `juggling` | sub-agents run |
| `sweeping` | the agent compacts its memory |
| `notification` | a chat waits for the user: an approval or a question |
| `attention` | a task finished (plays once) |
| `error` | a task failed (plays once) |
| `sleeping` / `waking` | asleep / just woken up |
| reactions `tapLeft`, `tapRight`, `tickle`, `annoyed`, `drag` | tapped on a side, tapped 3 times quickly, 5 times, picked up |
| `walk` (roam) | walking around; draw it facing right, it is mirrored for left |
| AntiGem moves `dance`, `eat`, `special`… | the pet's menu: Dance, Treat, its signature move |

Full format (timings, intro clips, tiers, hit boxes, speech lines, colour looks, frame events, body motion):
**[FORMAT.md](FORMAT.md)**.

### 5. Tips for a great pet

- **Readable small:** the body is shown about 50 dp tall. Big eyes, a clear silhouette, a dark outline.
- **Every state reads at a glance:** a laptop for working, a thought bubble for thinking, a "!" for waiting, confetti for done.
- **Keep the body still** between frames; animate what moves. A jittering body looks broken.
- **Light on the phone:** 6–10 fps is plenty (the phone only redraws when the picture changes); repeat frames to hold a pose
  (repeats are free); keep the zip under ~2 MB.
- **No ground shadow in the art:** AntiGem draws one (`"motion": {"shadow": 1}`); or draw your own and leave it off.

### 6. Check and build

```sh
python3 tools/build.py --check     # checks every pet (what the pull-request check runs)
python3 tools/build.py             # also makes preview.png, dist/<id>.zip, index.json and the table above
```

Test it in the app before you share it: zip `pack/` (or use `dist/<id>.zip`) and import it in
**Settings → Pets → Import a pack**.

## Share it here

Your pet stays in **your own GitHub repository**. This repository only lists it: one small file in
[`community/`](community/), pinned to the commit a maintainer reviewed. The Pet Store shows it with the others and
downloads it from your repository after checking its SHA-256.

1. Put the pet folder (`store.json`, `pack/`, and `src/` if you like) in a public repository and run
   `python3 tools/build.py --pet <folder>` (copy `tools/` from here): it checks the pet and writes `preview.png` and
   `<id>.zip` next to `store.json`. Commit and push them.
2. Fork this repository, add `community/<id>.json` pointing at that commit, and open a pull request. The check must
   pass, then a maintainer reviews the pet. Every pet and every update is reviewed.

The details: [community/README.md](community/README.md).

Rules: your own art (or art you may share under the licence you pick), no existing characters, brands or mascots,
nothing unsafe for work, one pet per folder.

## Host your own pet repository

Any GitHub repository with this layout works as a store source: `index.json` at the root of the default branch, the
zips and previews it lists. Copy `tools/` from here, add your pets, run `python3 tools/build.py`, push, then in the app:
**Pet Store → Add source →** your repository's link.

## Licence

Each pet has its own licence (see its `store.json` and the table above).
