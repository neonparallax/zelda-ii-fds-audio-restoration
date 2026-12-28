# Zelda II – FDS Audio Restoration

**Version 1.0 · by Neon Parallax**

**Enhanced music for Zelda II that takes advantage of the extra audio channel.**

Zelda II came out in Japan on the Famicom Disk System, as Link no Bouken, before it reached the US on a cartridge. The disk system had an extra sound channel that the NES lacks, so the music and several sound effects were redone for the cartridge, with other instruments and keys and a different battle theme. This hack converts the US cartridge game to the Namco 163, a cartridge chip with its own sound channels, to bring that sound back.

- The music and sound effects of the Japanese disk version, restored to the US game
- The music no longer cuts out when a sound effect needs one of its channels, as it does in both originals: a spare channel plays the missing notes
- Enhanced Audio: disk and cartridge sounds combined, with a new bass line in the overworld, town, battle, palace, Great Palace and boss themes, the short fanfares, and the ending and credits (every piece except the title theme)
- Sound only: gameplay, text and graphics are not changed

<img src="screenshots/title.png" width="256" alt="Title screen"> <img src="screenshots/zelda.png" width="256" alt="Zelda asleep in the North Palace"> <img src="screenshots/boss.png" width="256" alt="Horsehead boss fight"> <img src="screenshots/graveyard.png" width="256" alt="The graveyard"> <img src="screenshots/game-over.png" width="256" alt="Game Over">

## Versions

- FDS Audio: the disk version's sound from the title screen to Game Over, with nothing added.
- Enhanced Audio: the disk version's title and town music, East Hyrule battle theme and some effects, the cartridge's sound for the rest, and the added bass line.

Which one to play is a matter of taste. Both are also available for ShadowOne333's [Zelda 2 Redux](https://www.romhacking.net/hacks/5440/).

## How it was made

The Namco 163 is a different chip from the disk system's, so the disk sounds had to be rebuilt on it and then matched, by measurement and by ear. Test builds were compared with recordings of the disk version in an emulator, then played on an Analogue Nt Mini Noir, with a test disk of the original sounds for comparison. What did not sound right, such as a hit that came out about a whole step too low, went back for another round. It took more than twenty test builds over several weeks.

Neon Parallax directed the project, chose every sound and judged each round by ear on hardware, with Claude (AI) as a coding assistant. The result came from many rounds of listening, notes and fixes, not from a single prompt.

## Download

Get the zip from the [latest release](../../releases/latest): one for the original game, one for Redux. Apply the patches with any BPS patcher (Floating IPS, RomPatcher.js). BPS checks the ROM and refuses the wrong one. **No ROMs are provided.**

### For the original game

The base is `Zelda II - The Adventure of Link (USA).nes` **with** its 16-byte iNES header.

| | CRC32 | SHA-1 |
|---|---|---|
| Zelda II (USA), with header (the patches apply to this) | `E3C788B0` | `353489a57f24a429572e76bd455bc51d821f7036` |
| Zelda II (USA), without header (No-Intro) | `BA322865` | `11333adb723a5975e0ecca3aee8f4747aa8d2d26` |
| FDS Audio 1.0 | `2F2387DB` | `cbaa137e0c69c868f26d79624b1439dd05bd19f3` |
| Enhanced Audio 1.0 | `12654887` | `eac5c64755d20db83aee99911aa0f67f495621e3` |

If your copy has no header (CRC32 `BA322865`, the No-Intro file), add this header to the front first:

    4E 45 53 1A 08 10 12 00 00 00 00 00 00 00 00 00

### For Zelda 2 Redux

1. Start with Zelda II - The Adventure of Link (USA) with its header (CRC32 E3C788B0).
2. Apply Zelda2-Redux.ips from Zelda 2 Redux 3.0, as offered on romhacking.net (July 2023 files). Check the result: CRC32 E3CA2E21. The 3.0 release on Redux's GitHub page and the current GitHub files are different and will be refused.
3. Apply one of the two patches: Zelda II - Redux + FDS Audio 1.0.bps, or Zelda II - Redux + Enhanced Audio 1.0.bps.

| | CRC32 | SHA-1 |
|---|---|---|
| Zelda 2 Redux 3.0 (the patches apply to this) | `E3CA2E21` | `42ac805509d7eeed6be17f93215eebc92f52ffd5` |
| Redux + FDS Audio 1.0 | `08E69737` | `2cf1af02d817032dad67b9ca1c5c3a6b0a833d32` |
| Redux + Enhanced Audio 1.0 | `58CE28E0` | `b9be6c772278b95636f91522e40bace835a6c8c8` |

The July 2023 Redux files are also in [Redux's GitHub history](https://github.com/ShadowOne333/Zelda2-Redux/tree/e47f60e86648d789f1ad7533f6ea7a9d48864264).

### Redux options

Zelda 2 Redux comes with optional patches of its own. They are not included here; use the ones from the Redux download. There are two ways to use them.

**After step 3:** these work on top of the finished ROM.

- **Sound:** Change Text Sound, Remove Text Sound
- **Experience:** Static Exp At Palace Crystal, New Exp, FDS Exp Requirements
- **Difficulty:** Original Spell Magic Consumption, Reduce Lag
- **Look:** FDS King's Tomb, Original Title Screen Palette, Tunic Change at Lvl 7
- **Other:** Secret

**Before step 3:** every other option, except the three battle theme ones, has to go in first, because FDS Audio moves the code or graphics it changes. Apply the options to the Redux ROM from step 2 (those listed above can go in at the same time). Then, instead of the patch in step 3, apply the matching .xdelta patch from the folder "For Redux with options", for example with RomPatcher.js. Add nothing after that.

**No ROM check.** The .xdelta patches cannot check the ROM. They also apply to a wrong version of Redux, and the game may then break. Make sure the ROM in step 2 has the CRC32 E3CA2E21 before adding any options.

With either way, use only one of the options that change the same thing. The three battle theme options do not work with FDS Audio, because it sets the battle themes itself.

## Where each sound comes from

- The FDS Audio version is the disk version's sound: its title theme, all of its area music with its lighter vibrato, and its own sound effects, including those for taking damage and Game Over. Nothing is added to the music.
- The Enhanced Audio version combines the two and adds to them. From the disk: the title theme, the town theme, the battle theme in East Hyrule, and the spell, locked door and Great Palace barrier sounds. From the cartridge: the battle theme in West Hyrule, the longer boss theme, the remaining area music, the flute, the raft, and the town text, shield block, taking damage and Game Over sounds. It also adds a bass line to the overworld, town, battle, palace, Great Palace and boss themes, the short fanfares, and the ending and credits (every piece except the title theme); it is in neither original and follows the game's own bass an octave lower. The shield block sound also plays through, instead of starting over many times a second while something presses on the shield.

## What it runs on

The result uses mapper 19 (Namco 163) and needs an emulator, flash cartridge or FPGA console that supports it with expansion audio. Without expansion audio the game runs, but the added voices are missing. The balance between the Namco 163 and the NES's own sound differs between players and devices, so the level of the added voices may need adjusting to taste.

## Testing

- Both versions were compared with the original game in automated tests, which found no gameplay differences. The music and effects of the FDS Audio version were also compared with the disk version's own sound engine. The music and sound effects of both were checked by ear on an Analogue Nt Mini Noir, in a sound test program and in play. The finished version of each was then played on it.
- Redux: a build with the Enhanced Audio sound and six Redux options was played to 100% completion on an Analogue Nt Mini Noir, before the sound effects were redone. The finished version of each Redux build was also played on it. Both released versions were compared with Redux in automated tests, which found no gameplay differences.

## Building from source

The scripts in `tools/` rebuild the patched ROMs on macOS. They need Python 3 with `numpy` and `py65`, the Mesen 2.1.1 app (run once, so that its core is installed) and these files, none of which are included. Put them in `tools/`:

- `vanilla.nes`: *Zelda II: The Adventure of Link* (USA), with header
- `lnb.fds`: *Link no Bouken* (Japan) (Rev 1), CRC32 `3024CAD5`
- `redux_plain.nes`: Zelda 2 Redux (CRC32 `E3CA2E21`)
- `disksys.rom`: the Famicom Disk System BIOS

Then, from `tools/`:

    python3 make.py 1.0 --wave --hybrid --redux

The sound effects are made from recordings of the disk, so the first run takes several minutes. The other scripts in `tools/` are the author's test tools and are kept for reference.

## Credits

- **Neon Parallax**: concept, sound choices, design, hardware testing
- Made with the help of **Claude** (Anthropic): ROM hacking, sound driver, test tools
- [Zelda 2 Redux](https://www.romhacking.net/hacks/5440/) by **ShadowOne333** and contributors. The idea of using the disk battle theme only in East Hyrule comes from Redux (**IcePenguin**).

*Zelda II: The Adventure of Link* is © Nintendo. This project distributes patches only.
