"""Zelda II: Link no Bouken (disk) against the cartridge ports. See ../README.md for what each field means."""
from pathlib import Path
W = Path(__file__).resolve().parents[3]
IMAGE = Path(__file__).resolve().parents[2] / 'lnb.fds'
DISK = dict(entry=0x6340, base=['MAIN-PRG'], stub=0x6000)
OVL = {0: 'GROUND-0', 1: 'TOWN-000', 3: 'CASTLE-0', 5: 'CASTLE-L'}      # sound data that comes with each kind of area
# cartridge: hook = the call of the sound engine in the frame routine, restore = just after it; start the game from power on (new save file)
CART = dict(hook=0xC1C1, restore=0xC1C9, chip='n163', n163_reg=0x60, arm='frame >= 940',
    inputs=[(300, 305, 'start'), (400, 405, 'start'), (460, 465, 'a'), (480, 485, 'a'), (540, 545, 'select'), (560, 565, 'select'), (580, 585, 'select'), (620, 625, 'start'), (700, 705, 'start')])
def _i(key, name, area, addr, val, secs, kind='fx', extra=(), region=0):
    p = [(addr, val), *extra]
    return dict(key=key, name=name, kind=kind, secs=secs, disk=dict(load=[OVL[area]], pokes=p), cart=dict(pokes=p, hold=[(0x707, area), (0x706, region)]))
ITEMS = [_i('02', 'Blocked hit', 0, 0xEC, 0x02, 1.5), _i('04', 'Spell', 0, 0xEC, 0x04, 2), _i('08', 'Flute', 0, 0xEC, 0x08, 5), _i('10', 'Link hurt', 0, 0xEC, 0x10, 1.5),
    _i('20', 'Game Over', 0, 0xEC, 0x20, 4), _i('40', 'Great Palace barrier', 5, 0xEC, 0x40, 4), _i('60', 'Town text', 1, 0xEC, 0x60, 1, extra=[(0x7DC, 0)]),
    _i('80', 'Locked door', 3, 0xEC, 0x80, 2), _i('C0', 'Raft', 0, 0xEC, 0xC0, 6),
    _i('m-over', 'Overworld music', 0, 0xEB, 1, 20, 'music'), _i('m-battle', 'Battle music', 0, 0xEB, 4, 12, 'music'), _i('m-town', 'Town music', 1, 0xEB, 1, 20, 'music'),
    _i('m-palace', 'Palace music', 3, 0xEB, 1, 20, 'music'), _i('m-boss', 'Palace boss music', 3, 0xEB, 8, 12, 'music'), _i('m-great', 'Great Palace music', 5, 0xEB, 1, 20, 'music')]
_l = [(6 * n, 0xEC, 0x60) for n in range(1, 12)]; _t = _i('text', 'Town text, 12 letters', 1, 0xEC, 0x60, 2, extra=[(0x7DC, 0)])      # as in the game and both sound tests: a letter every 6 frames
_t['disk']['later'] = _l; _t['cart']['later'] = _l; ITEMS.insert(7, _t)
ITEMS.append(dict(key='title', name='Title music', kind='music', secs=60, disk=dict(load=[], entry=0xC15C, pokes=[(0xEA, 1)]), cart=dict(boot=True, hook=0x8000, arm='true', inputs=[], pokes=[], hold=[], restore=-1)))
# the real disk game, booted with the FDS BIOS and played into the first room: used by check_reference.py to prove the NSF route is the same sound
REAL = dict(hook=0x6340, arm='frame >= 3500', keys=['02', '04', '08', '10', '20', 'C0'],
    inputs=[(1300, 1305, 'start'), (1500, 1505, 'start'), (1560, 1565, 'a'), (1580, 1585, 'a'), (1640, 1645, 'select'), (1660, 1665, 'select'), (1680, 1685, 'select'), (1720, 1725, 'start'), (2750, 2755, 'start')])
# Neon Parallax on the NT Mini. '' = the comparer should mark nothing; a word = what its marks must say; None = he heard a fault that no mark names yet, so it is not tested.
_B = 'Zelda II FDS Audio/builds/Test %s/Zelda II - The Adventure of Link (FDS Audio Test %s).nes'
VERDICTS = [dict(rom=_B % ('1.1c', '1.1c'), when='1.1c, 2026-12-24', ok={
    'text': ('machine gun', 'not even remotely close, like a machine gun'), '02': ('top pitch', 'very close but about a whole step too low'), '20': ('top pitch', 'maybe 3-4 whole steps too low at its peak'),
    '80': ('', 'very very close'), '40': ('', 'very very close'), '10': ('', 'very very close'), '04': ('', 'so close, missing some power, probably close enough')}),
  dict(rom=_B % ('1.1e', '1.1e'), when='1.1e, 2026-12-25', ok={
    '04': ('static', 'B closest, but introduces static that is not on the disk'), '10': ('static', 'both ring out too much, the original is more muted'),
    '02': (None, 'pretty far: weak, no boing or buzz'), '20': ('', 'sounds good now, not loud enough'), 'text': (None, 'getting closer but needs work')})]
KNOWN = [('1.1c', '10'), ('1.1c', '04')]      # disagree and cannot be mended: the same data was "very very close" in 1.1c and "rings out" in 1.1e
ORDER = [('02', '1.1c', '1.1e')]      # the first is nearer the disk to his ear
