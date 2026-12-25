"""Lithophane desk lamp

A customisable photo lamp: your photo as a lithophane, with a lamp and attachments around it.
It is built up one step at a time: first the lithophane alone, plain until one of My lithophanes is chosen for it, then the
curved lamp around it, then what stands on either side. A curved photo lithophane stands in a slot in front of a battery LED
puck light (71.1 mm across, 25.4 mm thick, bought). The puck drops into a cradle at the arc's centre, so every point of the
picture is the same distance from the light.
On each side, as seen from behind the lamp, a pen holder, a card and pen holder, or a phone stand pushes onto two pegs.
Small: picture 115 x 90 mm. Medium: 152 x 119 mm.
A name can be engraved on the front of every phone stand, the side the visitor sees; a / starts a second line.
The name is cut in finish(name, shape, p), so only the stands that are shown get it.
The puck light is shown where it sits, and is bought, not printed.
"""
# Lamp design: Suhas Badadal (Afterlight Engineering)

from build123d import *
import math

# A product line: every choice in PARAMS, in both sizes, is a lamp that was printed, fitted and sold as drawn here.
PRODUCT_LINE = True

# How to change this lamp, for whoever changes it, a person or an AI:
# - The choices are the tested lamp. Anything changed beyond them is the person's own version, not printed by us yet.
#   Say so in one sentence when you change it, and never call a changed version tested.
# - Free to change: the lithophane of a size in LITHOS (height, inner_radius, arc_degrees, thickness of 0.8 to 3 mm).
#   layout() works the slot, rim, pillars and the light's height out of it, so the base follows by itself.
# - Keep as they are: the cradle of the bought puck light (PUCK, 71.1 mm across), the pocket of the bought MagSafe charger
#   (CHARGER, 55.9 x 5.6 mm), the pegs and their holes between the base and the side parts (PEG), and the Lithophane's
#   white filament (LOCKED) and its print settings (LITHO_PRINT). Light only comes through white PLA+.
# - ROUNDINGS are the edges of the printed parts, found by their places and lengths. A changed size keeps the edges
#   that still match and leaves the others sharp: round those again with fillet if they should be soft.

# The choices. Size draws the lamp anew. Left and right only pick which of the drawn side parts are shown,
# so every side part is drawn once for each size, and each says by its number which choice shows it.
SIZES = ("small", "medium")
KINDS = {0: ("pens", "cards", "phone", "magsafe", "big"), 1: ("pens", "cards", "phone", "universal")}
SHOWN_BY = {"pens": 1, "cards": 2, "phone": 3, "magsafe": 4, "big": 5, "universal": [4, 5]}  # medium: one stand for every phone
TITLES = {"pens": "Pen holder", "cards": "Card and pen holder", "phone": "Phone stand", "magsafe": "MagSafe stand",
          "big": "MagSafe stand, big phones", "universal": "MagSafe stand, any phone"}
# What the list calls each one inside its folder, "Left side" or "Right side". The medium lamp has one MagSafe stand for every phone
LABELS = {**TITLES, "universal": "MagSafe stand"}

# Built up one step at a time: first the lithophane alone, plain until a photo is chosen, and its size. Then the lamp around it,
# and then, with a lamp, what stands at each side. MagSafe big is only for the small lamp: the medium one has a single MagSafe
# stand for every phone, and a pick of MagSafe big moves to it there
PARAMS = {
    "photo": {"label": "Lithophane", "lithophane": "Lithophane", "sized_by": "size"},
    "size": {"label": "Size", "choices": ["Small", "Medium"], "value": 0},
    "lamp": {"label": "Lamp", "choices": ["None", "Curved lamp"], "value": 0, "picks": True},
    "left": {"label": "Left side", "choices": ["None", "Pens", "Cards and pens", "Phone", "MagSafe", "MagSafe big"], "value": 0, "picks": True,
             "groups": {"Holders": [1, 2], "Phone stands": [3, 4, 5]},
             "only": {"Pens": {"lamp": 1}, "Cards and pens": {"lamp": 1}, "Phone": {"lamp": 1}, "MagSafe": {"lamp": 1}, "MagSafe big": {"lamp": 1, "size": 0}}},
    "right": {"label": "Right side", "choices": ["None", "Pens", "Cards and pens", "Phone", "MagSafe", "MagSafe big"], "value": 0, "picks": True,
              "groups": {"Holders": [1, 2], "Phone stands": [3, 4, 5]},
              "only": {"Pens": {"lamp": 1}, "Cards and pens": {"lamp": 1}, "Phone": {"lamp": 1}, "MagSafe": {"lamp": 1}, "MagSafe big": {"lamp": 1, "size": 0}}},
    "name": {"label": "Name on the phone stand (/ starts a 2nd line)", "text": "", "max": 40,
             "only": [{"lamp": 1, "left": [3, 4, 5]}, {"lamp": 1, "right": [3, 4, 5]}]},  # shown with a phone stand on either side
}
WHITE = "white"  # the lithophane is white PLA+, and so is the rest until a colour is chosen. The lamps we sell are Numakers PLA+ Simply Silver
LOCKED = "Light comes through white PLA+ only, so the photo shows when the lamp is on."
# How the lamps we sell are printed (projects/lithophane/_scripts/build.py). PRINT: the lamp base and all that says nothing else.
# 4 walls keep a lit lamp opaque, 7 bottom layers, the seam at the back, the outer wall slower for a clean face.
PRINT = {"seam": "back", "outer_wall_speed": 100, "outer_wall_acceleration": 3000, "walls": 4, "bottom_layers": 7}
# The lithophane prints as the Bambu Studio preset "0.12mm Curved Lithophane @BBL A1" does (25 Dec 2026, on top of
# "0.12mm High Quality @BBL A1"), all its inheritance resolved: 7 walls of 0.45 mm lines, arachne, a 15 mm brim 0.03 mm
# off, the seam at the back, and High Quality's speeds. It replaces the older recipe of build.py. Its slower accelerations
# (2000 / 4000) are for a whole plate in Bambu Studio, so a part can't say them. It never gets supports: it prints standing
LITHO_PRINT = {"layer_height": 0.12, "walls": 7, "infill": 15, "infill_pattern": "gyroid", "top_layers": 5, "top_thickness": 0.6, "bottom_layers": 5,
               "brim": 15, "brim_gap": 0.03, "seam": "back", "wall_generator": "arachne", "line_width": 0.45,
               "outer_wall_speed": 60, "inner_wall_speed": 150, "infill_speed": 180, "solid_infill_speed": 180, "gap_infill_speed": 230,
               "top_surface_speed": 150, "overhang_1_4_speed": 60, "overhang_2_4_speed": 30, "overhang_3_4_speed": 10, "overhang_4_4_speed": 10,
               "bottom_colour_layers": 5, "supports": "none", "support_top_gap": 0.12, "support_bottom_gap": 0.12, "support_angle": 20}
# Holders and stands: 3 walls keep the 0.8 mm name in solid wall, 10 % gyroid inside, 5 top layers close cleanly over it
SIDE_PRINT = {"walls": 3, "infill": 10, "infill_pattern": "gyroid", "top_layers": 5, "bottom_layers": 4}
NAME_FONT = "Optima"  # refined, and its strokes engrave cleanly

BIG = 1000.0
WALL = 2.4  # walls and floors of the side parts

# The lithophane of each size: curved round the light, 90 degrees of arc
LITHOS = (
    {"height": 96.25, "thickness": 3.0, "inner_radius": 76.554, "arc_degrees": 90.0},
    {"height": 125.0, "thickness": 3.0, "inner_radius": 100.0, "arc_degrees": 90.0},
)
PUCK = {"diameter": 71.1, "thickness": 25.4, "fit": 0.3, "cradle_depth": 15.0, "lens": 56.0}
LAMP = {"slot_fit": 0.15, "end_clear": 0.3, "wall": 3.5, "rim_height": 14.0, "slot_depth": 6.0, "chamfer": 1.0,
        "lip": 3.0, "pillar_above": 2.0, "floor": 2.4, "rim_extension": 4.75}
# House-shaped pegs lying on the bed: holes 0.15 mm per side, pegs 0.10 mm fatter than nominal, a snug push fit
PEG = {"width": 6.0, "wall": 3.0, "length": 8.0, "clearance": 0.15, "fit": 0.10, "root": 1.0, "at": (0.3, 0.7)}
PEN_SEP_Y = (-11.0, -19.0)  # the pen holder's one wall: slips behind it, pens in front
# The phone stand. The charger sits where the phone's own MagSafe ring is
MAGSAFE = {"magsafe": True, "pocket_d": 56.2, "pocket_depth": 5.0, "pocket_chamfer": 0.8, "press_d": 55.9,
           "press_len": 2.0, "overhang_max": 45.0, "tilt": 15.0, "center_height": 78.0, "top_margin": 3.0,
           "behind_pocket": 1.2, "phone_width": 78.0, "phone_clear": 2.0, "outer_wall": 4.0, "phone_gap": 13.0,
           "lip_h": 5.0, "shelf_z": 4.5, "spacer": 0.0, "rise": False, "plug_w": 12.5, "plug_t": 6.5,
           "plug_len": 22.0, "plug_clear": 1.0, "skin": 2.0, "groove_w": 4.4, "groove_skin": 0.8}
PHONES = {"phone": {"magsafe": False, "phone_width": 81.0, "phone_gap": 12.0},
          "magsafe": {},
          "big": {"phone_width": 81.0, "center_height": 81.5, "phone_gap": 12.0, "rise": True},
          # medium: one stand for every phone, set for big ones, with a spacer that lifts a 6.1-inch phone 6.5 mm
          "universal": {"phone_width": 81.0, "center_height": 81.5, "phone_gap": 12.0, "spacer": 6.5}}
# Apple's MagSafe charger as bought: its pad, and the cable that leaves its edge (the original build's sizes)
CHARGER = {"d": 55.9, "t": 5.6, "cable_d": 3.5, "boot_d": 5.0, "boot_len": 8.0}
CARD_PEN = {"width": 98.0, "lip_t": 4.6, "lip_h": 13.0, "floor": 2.0, "trough": 13.0, "fillet": 3.0, "tilt": 15.0,
            "slab": 3.0, "groove_w": 1.0, "groove_d": 0.4, "groove_pitch": 2.0, "pockets": 4, "pocket_r": 3.0,
            "groove_stop": 4.0}


# ---- the arc: the light at the origin, the lithophane on -Y ----

def pt(r, half, side=1):
    a = math.radians(half)
    return side * r * math.sin(a), -r * math.cos(a)


def add(half, mm, radial):
    return half + math.degrees(mm / radial)


def band(r1, r2, half, plane=Plane.XY):
    with BuildSketch(plane) as sk:
        with BuildLine():
            ThreePointArc(pt(r2, half, -1), (0, -r2), pt(r2, half, 1))
            Line(pt(r2, half, 1), pt(r1, half, 1))
            ThreePointArc(pt(r1, half, 1), (0, -r1), pt(r1, half, -1))
            Line(pt(r1, half, -1), pt(r2, half, -1))
        make_face()
    return sk.sketch


def poly(points):
    with BuildSketch() as sk:
        Polygon(*points, align=None)
    return sk.sketch


def layout(g, centred):
    """Every size of the lamp, from the lithophane and the light."""
    P = LAMP
    face = g["inner_radius"]
    slot_in, slot_out = face - P["slot_fit"], face + g["thickness"] + P["slot_fit"]
    rim_in, rim_out = slot_in - P["wall"], slot_out + P["wall"]
    slot_half = add(g["arc_degrees"] / 2, P["end_clear"], face)
    rim_half = add(slot_half, P["rim_extension"], rim_out)
    lip_half = add(slot_half, -P["lip"], slot_out)
    slot_floor_z = P["rim_height"] - P["slot_depth"]
    pillar_z = slot_floor_z + g["height"] + P["pillar_above"]
    cup_r = (PUCK["diameter"] + PUCK["fit"]) / 2
    # medium: the puck's centre at the picture's middle height. Small: the puck sits on its seat, as printed
    zc = slot_floor_z + g["height"] / 2 if centred else slot_floor_z + cup_r
    y_back = PUCK["thickness"] / 2 + P["wall"]
    y_slope = pt(slot_in, slot_half)[1] + P["wall"]
    if abs(pt(rim_out, rim_half)[1] - y_slope) < 1.5 and -y_slope < rim_out:
        rim_half = math.degrees(math.acos(-y_slope / rim_out))  # no sub-millimetre edge on the pillar top
    k = (pillar_z - zc) / max(y_back - y_slope, 1e-6)
    z_t = zc + P["wall"] * k
    arch_r = math.hypot(cup_r, z_t - zc)
    uz = (z_t - zc) / arch_r
    cove_r = arch_r * uz / (1 - uz)
    return {"slot_in": slot_in, "slot_out": slot_out, "rim_in": rim_in, "rim_out": rim_out, "slot_half": slot_half,
            "rim_half": rim_half, "lip_half": lip_half, "slot_floor_z": slot_floor_z, "pillar_z": pillar_z,
            "cup_r": cup_r, "zc": zc, "y_back": y_back, "y_front": PUCK["thickness"] / 2 - PUCK["cradle_depth"],
            "y_slope": y_slope, "z_t": z_t, "arch_r": arch_r, "cove_r": cove_r,
            "back_half_w": (arch_r + cove_r) * cup_r / arch_r, "lip_corner": pt(rim_in, lip_half)}


# ---- the lamp ----

def slot_cut(s, z0, z1):
    return Pos(0, 0, z0) * extrude(band(s["slot_in"], s["slot_out"], s["slot_half"]), z1 - z0)


def slot_chamfer(s, z_top, c):
    lo = band(s["slot_in"], s["slot_out"], s["slot_half"], Plane.XY.offset(z_top - c))
    hi = band(s["slot_in"] - c, s["slot_out"] + c, add(s["slot_half"], c, s["slot_in"]), Plane.XY.offset(z_top + 0.001))
    return loft([lo.faces()[0], hi.faces()[0]])


def footprint(s):
    x0, y0 = pt(s["rim_out"], s["rim_half"])
    with BuildSketch() as sk:
        with BuildLine():
            ThreePointArc(pt(s["rim_out"], s["rim_half"], -1), (0, -s["rim_out"]), pt(s["rim_out"], s["rim_half"]))
            Polyline((x0, y0), (s["back_half_w"], s["y_back"]), (-s["back_half_w"], s["y_back"]), (-x0, y0))
        make_face()
    return sk.sketch


def wall_inner_x(s, y):
    x1, y1 = s["lip_corner"]
    return s["cup_r"] + (x1 - s["cup_r"]) * (y - s["y_front"]) / (y1 - s["y_front"])


def side_profile(s):
    """Each side is one straight slope, from the back corner at the puck's centre height up to the pillar top."""
    with BuildSketch(Plane.YZ) as sk:
        Polygon((-BIG, -1), (-BIG, s["pillar_z"]), (s["y_slope"], s["pillar_z"]), (s["y_back"], s["zc"]),
                (s["y_back"] + 1, s["zc"]), (s["y_back"] + 1, -1), align=None)
    return extrude(sk.sketch, BIG, both=True)


def back_plate(s):
    """An arch over the puck that flows through a concave cove into each back corner."""
    B, R, Rc, ZC, ZT, CR = s["back_half_w"], s["arch_r"], s["cove_r"], s["zc"], s["z_t"], s["cup_r"]

    def cove_mid(sx):
        cx, cz = sx * B, ZC + Rc
        a0, a1 = -math.pi / 2, math.atan2(ZT - cz, sx * CR - cx)
        am = (a0 + a1) / 2 if sx > 0 else (3 * math.pi / 2 + (a1 % (2 * math.pi))) / 2
        return cx + Rc * math.cos(am), cz + Rc * math.sin(am)

    with BuildSketch() as sk:
        with BuildLine():
            Line((-B, 0), (B, 0))
            Line((B, 0), (B, ZC))
            ThreePointArc((B, ZC), cove_mid(1), (CR, ZT))
            ThreePointArc((CR, ZT), (0, ZC + R), (-CR, ZT))
            ThreePointArc((-CR, ZT), cove_mid(-1), (-B, ZC))
            Line((-B, ZC), (-B, 0))
        make_face()
    return extrude(Pos(0, s["y_back"], 0) * (Rot(90, 0, 0) * sk.sketch), LAMP["wall"], dir=(0, -1, 0))


def lamp_base(s):
    P = LAMP
    fp = footprint(s)
    prism = extrude(fp, BIG)
    rim = extrude(band(s["rim_in"], s["rim_out"], min(s["rim_half"] + 12.0, 179.0)), P["rim_height"]) & prism
    rim -= slot_cut(s, s["slot_floor_z"], P["rim_height"] + 1)
    rim -= slot_chamfer(s, P["rim_height"], P["chamfer"])
    part = extrude(fp, P["floor"]) + rim
    yf = -(s["rim_out"] + 10.0)
    yfr = s["y_front"]
    with BuildSketch() as cv:
        Polygon((wall_inner_x(s, yfr), yfr), (wall_inner_x(s, yf), yf), (-wall_inner_x(s, yf), yf),
                (-wall_inner_x(s, yfr), yfr), align=None)
    with BuildSketch() as light:
        Circle(s["rim_in"])
    cavity = cv.sketch & light.sketch
    front_open = band(s["rim_in"] - 1.0, BIG, s["lip_half"])
    part += extrude(fp - cavity - front_open, s["pillar_z"]) & side_profile(s)
    part += back_plate(s)
    cd = PUCK["cradle_depth"]
    yu = yfr + (cd - 1) / 2
    u_tool = Pos(0, yu, s["zc"]) * Cylinder(s["cup_r"], cd + 1, rotation=(90, 0, 0))
    u_tool += Pos(0, yu, s["zc"] + BIG / 2) * Box(2 * s["cup_r"], cd + 1, BIG)
    part -= u_tool.clean()
    part -= slot_cut(s, s["slot_floor_z"], s["pillar_z"] + 1)
    part -= slot_chamfer(s, s["pillar_z"], P["chamfer"])
    return part.clean()


# ---- rounding: the same edges and radii as the printed parts ----

# Every rounding of the printed parts, in the order it was done: a radius, then the edges it took, each by its
# centre (x, y, z) and length. The original build tried each outside edge and kept those that rounded cleanly;
# these are the ones it kept, so each rounding here works first time.
ROUNDINGS = {
    "lamp0": ((2,(-56.82,-60.78,60.12,92.25,56.82,-60.78,60.12,92.25,-0,-83.2,14,125.08,-49.78,-53.26,60.12,92.25,49.78,-53.26,60.12,92.25,)),
        (1.5,(-0,-72.9,14,109.6,)),
        (1.2,(-49.31,-51.55,106.25,2.56,49.31,-51.55,106.25,2.56,-49.84,-53.23,106.25,0.96,49.84,-53.23,106.25,0.96,-56.85,-59.94,106.25,3.19,56.85,-59.94,106.25,3.19,)),),
    "lamp1": ((2,(-73.42,-77.35,74.5,121,73.42,-77.35,74.5,121,-0,-106.65,14,161.96,-66.33,-69.88,74.5,121,66.33,-69.88,74.5,121,)),
        (1.5,(-0,-96.35,14,146.32,)),
        (1.2,(-65.58,-68.23,135,2.95,65.58,-68.23,135,2.95,-66.35,-69.87,135,0.67,66.35,-69.87,135,0.67,-73.45,-76.51,135,3.18,73.45,-76.51,135,3.18,)),),
    "pens0": ((2,(81.61,16.2,21.85,43.7,81.24,-17.97,75.83,94.17,)),
        (1,(63.99,-52.18,106.25,5.34,73.09,-34.46,91.34,32.74,66.3,-46.03,102.22,1.87,50.5,-9.12,67.52,4.35,64.95,-9.8,68.15,25.11,46.71,1.08,57.92,24.82,79.68,-8.86,67.27,5.26,44.15,12.34,47.33,6.9,80.78,2.08,56.98,25.12,61.89,13.8,45.96,30.33,79.17,12.93,46.78,5.05,)),),
    "pens1": ((2,(105.41,16.2,35.25,70.5,103.21,-26.88,103.94,109.63,)),
        (1,(80.57,-69.03,135,5.75,92.04,-48.96,121.08,41.49,82.12,-64.08,132.81,1.68,57.06,-17.27,96.48,3.75,79.47,-17.8,96.89,41.39,50.18,-3.25,85.6,34.46,102.23,-16.97,96.25,4.8,44.41,12.24,73.57,6.97,104.23,-2.07,84.68,33.43,73.86,13.8,72.36,53.63,102.79,12.92,73.04,4.95,)),),
    "cards0": ((1,(47.61,59.6,43.7,100.06,97.36,42.62,44.55,5.8,98,12.65,2,5.3,98,17.12,2.62,3.93,98,24.89,29.23,51.77,98,36.02,50.27,11.87,97.93,8.79,2,2.42,96.93,5.5,2.86,4.91,96.42,4.6,9,8,92.8,1.23,13,10,44,0,13,88,49,34.65,65.63,100.81,2.4,53.8,61.94,36.88,3.42,69.8,47.33,6.9,14.07,67.9,45.96,16.29,23.42,64.17,46.59,4.35,23.9,50.63,58.57,31.97,13.15,39.39,71.73,22.12,26.3,49.2,59.16,28.53,27.32,62.09,47.33,6.9,37.97,60.19,45.96,16.29,47.32,56.47,46.59,4.35,47.8,46.03,55.79,23.63,37.05,37.9,66.17,22.12,50.2,44.6,56.38,20.19,51.22,54.38,47.33,6.9,61.87,52.48,45.96,16.29,71.22,48.76,46.59,4.35,71.7,41.43,53.01,15.28,60.95,36.41,60.61,22.12,74.1,40.01,53.6,11.85,75.12,46.68,47.33,6.9,85.77,44.78,45.96,16.29,95.12,41.05,46.59,4.35,95.6,36.84,50.23,6.94,84.85,34.92,55.05,22.12,48.21,4.6,13,96.42,)),),
    "cards1": ((1,(47.83,74.82,70.5,105.22,97.44,51.32,71.05,4.99,98,12.65,2,5.3,98,17.12,2.62,3.93,98,28.34,42.08,78.38,98,43.88,76.12,13.21,92.8,1.23,13,10,96.42,4.6,9,8,96.93,5.5,2.86,4.91,97.93,8.79,2,2.42,44,0,13,88,49,42.05,93.25,101.81,2.4,68.19,89.87,49.28,3.61,90.72,73.57,6.97,14.4,87.5,72.36,17.05,23.48,82.75,72.78,3.75,23.9,63.85,85.98,42.5,13.15,47.27,101.15,22.34,26.3,61.84,86.62,38.01,27.51,79.78,73.57,6.97,38.3,76.55,72.36,17.05,47.38,71.81,72.78,3.75,47.8,57.51,82.73,31.24,37.05,45.53,94.66,22.34,50.2,55.5,83.37,26.74,51.41,68.83,73.57,6.97,62.2,65.6,72.36,17.05,71.28,60.86,72.78,3.75,71.7,51.17,79.48,19.97,60.95,43.79,88.16,22.34,74.1,49.16,80.12,15.47,75.31,57.88,73.57,6.97,86.1,54.66,72.36,17.05,95.18,49.91,72.78,3.75,95.6,44.82,76.23,8.7,84.85,42.05,81.66,22.34,48.21,4.6,13,96.42,)),),
    "phone0": ((3,(84.05,2.95,106.25,1.43,82.98,2.02,106.25,1.43,81.78,1.25,106.25,1.43,80.49,0.65,106.25,1.43,79.12,0.25,106.25,1.43,77.71,0.05,106.25,1.43,78.42,0.1,53.12,106.25,79.82,0.41,53.12,106.25,81.15,0.9,53.12,106.25,82.41,1.59,53.12,106.25,83.55,2.44,53.12,106.25,87,38.16,4.5,11.66,86.99,44.16,4.5,0.34,86.96,44.47,9.5,0.28,)),
        (2,(86.95,44.62,3.25,6.5,)),
        (1,(86.8,45.23,3.45,6.9,86.78,45.29,7.15,0.52,86.56,45.81,3.9,7.79,86.23,46.34,4.14,8.27,85.82,46.82,4.34,8.69,86.9,8.58,46.58,93.16,85.35,47.23,4.52,9.03,86.59,7.18,49.18,98.36,84.81,47.56,4.65,9.29,86.1,5.85,51.67,103.35,85.64,5,104.63,1.1,85.41,4.59,52.17,104.33,84.56,3.45,51.62,103.25,84.9,3.91,103.94,1.88,)),),
    "phone1": ((3,(84.05,2.95,135,1.43,82.98,2.02,135,1.43,81.78,1.25,135,1.43,80.49,0.65,135,1.43,79.12,0.25,135,1.43,77.71,0.05,135,1.43,78.42,0.1,67.5,135,79.82,0.41,67.5,135,81.15,0.9,67.5,135,82.41,1.59,67.5,135,83.55,2.44,67.5,135,87,46.3,4.5,12,87,53.31,9.5,2.01,86.98,54.6,9.5,0.57,)),
        (2,(86.96,54.88,3.25,6.5,)),
        (1.5,(87,52.3,5.5,2,87,52.3,3,3,)),
        (1,(86.9,8.58,61.45,122.91,86.84,55.44,3.43,6.86,86.64,55.98,3.84,7.68,86.59,7.18,64.06,128.11,85.17,57.68,4.57,9.15,86.1,5.85,66.55,133.1,85.7,5.12,133.45,1.4,85.41,4.59,66.54,133.09,84.56,3.45,66,132,84.9,3.91,132.69,1.88,)),
        (0.6,(85.62,57.34,4.43,8.87,)),),
    "magsafe0": ((1,(41,29.46,15.23,22.78,33.75,24.18,34.91,26.25,48.25,24.18,34.91,26.25,33.75,25.17,21.58,5,48.25,25.17,21.58,5,33.75,20.29,47.89,1.15,48.25,20.29,47.89,1.15,33.75,18.73,47.91,2.2,48.25,18.73,47.91,2.2,33.75,16.7,47.38,2,48.25,16.7,47.38,2,41,5.23,102.54,165.06,41,3.45,100.71,160.95,41,15.63,47.5,14.5,)),
        (0.6,(34.47,25.44,18.41,7.57,47.53,25.44,18.41,7.57,41,27.53,14.71,9.08,)),
        (3,(81.05,2.95,106.25,1.43,79.98,2.01,106.25,1.43,78.78,1.25,106.25,1.43,77.49,0.65,106.25,1.43,76.12,0.25,106.25,1.43,74.71,0.05,106.25,1.43,83.95,45.58,4.75,9.5,83.99,45.14,4.5,0.38,84,38.64,4.5,12.62,80.55,2.44,53.12,106.25,79.41,1.59,53.12,106.25,78.15,0.9,53.12,106.25,76.82,0.41,53.12,106.25,75.42,0.1,53.12,106.25,)),
        (1,(83.8,46.19,4.75,9.5,83.56,46.77,4.75,9.5,83.23,47.31,4.75,9.5,82.82,47.79,4.75,9.5,83.9,8.58,46.58,93.16,82.35,48.2,4.75,9.5,83.59,7.18,49.18,98.36,81.81,48.52,4.75,9.5,83.1,5.85,51.67,103.35,82.64,5,104.63,1.1,82.41,4.59,52.17,104.33,81.56,3.45,51.63,103.25,81.9,3.91,103.94,1.88,)),),
    "big0": ((1,(42.5,29.46,23.96,22.78,35.25,24.19,43.65,26.25,49.75,24.19,43.65,26.25,35.25,25.17,30.32,5,49.75,25.17,30.32,5,35.25,20.3,56.62,1.15,49.75,20.3,56.62,1.15,35.25,18.74,56.65,2.2,49.75,18.74,56.65,2.2,35.25,16.71,56.11,2,49.75,16.71,56.11,2,42.5,5.24,111.28,165.06,42.5,3.45,109.44,160.95,42.5,15.64,56.23,14.5,)),
        (0.6,(35.97,25.45,27.14,7.57,49.03,25.45,27.14,7.57,42.5,27.53,23.45,9.08,)),
        (3,(84.05,2.95,115,1.43,82.98,2.01,115,1.43,81.78,1.25,115,1.43,80.49,0.65,115,1.43,79.12,0.25,115,1.43,77.71,0.05,115,1.43,86.95,44.62,2.25,4.5,83.55,2.44,57.5,115,82.41,1.59,57.5,115,81.15,0.9,57.5,115,79.82,0.41,57.5,115,78.42,0.1,57.5,115,)),
        (2,(86.98,44.18,4.5,0.39,87,39.33,4.5,9.31,)),
        (1,(86.8,45.23,1.25,2.5,86.71,45.44,2.88,0.92,86.56,45.81,1.56,3.12,86.23,46.34,1.77,3.54,85.82,46.82,4.75,9.5,86.9,8.58,50.95,101.91,85.35,47.23,4.75,9.5,86.59,7.18,53.55,107.11,84.81,47.56,4.75,9.5,86.1,5.85,56.05,112.1,85.64,5,113.38,1.1,85.41,4.59,56.54,113.08,84.56,3.45,56,112,84.9,3.91,112.69,1.88,)),),
    "universal1": ((1,(42.5,35.09,23.96,22.78,35.25,29.81,43.65,26.25,49.75,29.81,43.65,26.25,35.25,30.8,30.32,5,49.75,30.8,30.32,5,35.25,25.92,56.62,1.15,49.75,25.92,56.62,1.15,35.25,24.36,56.65,2.2,49.75,24.36,56.65,2.2,35.25,22.33,56.11,2,49.75,22.33,56.11,2,42.5,10.87,111.28,165.06,42.5,9.08,109.44,160.95,42.5,21.27,56.23,14.5,)),
        (0.6,(35.97,31.07,27.14,7.57,49.03,31.07,27.14,7.57,42.5,33.16,23.45,9.08,)),
        (3,(84.05,2.95,135,1.43,82.98,2.01,135,1.43,81.78,1.25,135,1.43,80.49,0.65,135,1.43,79.12,0.25,135,1.43,77.71,0.05,135,1.43,86.96,54.88,4.75,9.5,87,46.3,4.5,12,83.55,2.44,67.5,135,82.41,1.59,67.5,135,81.15,0.9,67.5,135,79.82,0.41,67.5,135,78.42,0.1,67.5,135,)),
        (2,(86.95,54.88,9.5,0.43,86.99,54.49,9.5,0.36,87,52.3,3,3,87,52.3,7,5,87,53.31,9.5,2.01,)),
        (1,(86.84,55.44,3.75,7.5,86.76,55.64,7.85,0.84,86.51,56.21,8.28,0.69,86.2,56.7,8.64,0.67,86.64,55.97,4.03,8.06,86.02,56.93,4.4,8.8,85.62,57.34,4.54,9.09,85.17,57.68,4.66,9.31,86.9,8.58,61.45,122.91,86.59,7.18,64.05,128.11,86.1,5.85,66.55,133.1,85.7,5.12,133.45,1.4,85.41,4.59,66.54,133.08,84.56,3.45,66,132,84.9,3.91,132.69,1.88,86.53,53.01,8.79,3.82,)),),
}


def rounded(shape, key):
    for r, flat in ROUNDINGS[key]:
        want = [flat[i:i + 4] for i in range(0, len(flat), 4)]
        edges = []
        for e in shape.edges():
            c, length = e.center(), e.length
            if any(abs(c.X - w[0]) < 0.03 and abs(c.Y - w[1]) < 0.03 and abs(c.Z - w[2]) < 0.03 and abs(length - w[3]) < 0.03 for w in want):
                edges.append(e)
        if edges:
            shape = shape.fillet(r, edges)
    return shape


def side_line(s):
    """The lamp's right-hand side wall: rim end p0 to back corner p1. n points away from the lamp."""
    p0 = Vector(*pt(s["rim_out"], s["rim_half"]), 0)
    p1 = Vector(s["back_half_w"], s["y_back"], 0)
    d = (p1 - p0).normalized()
    return p0, p1, d, Vector(d.Y, -d.X, 0)


def house(c, d, n, grow, start, length):
    plane = Plane(origin=(c - n * start), x_dir=(-d), z_dir=(-n))
    hw, h = PEG["width"] / 2 + grow, PEG["wall"]
    with BuildSketch(plane) as sk:
        Polygon((-hw, 0), (hw, 0), (hw, h + grow), (0, h + grow + hw), (-hw, h + grow), align=None)
    return extrude(sk.sketch, length)


def pegs(s, grow, extra):
    """Right-hand peg bodies (grow = fit) or holes (grow = clearance, a little longer)."""
    p0, p1, d, n = side_line(s)
    along = (p1 - p0).length
    return [house(p0 + d * (f * along), d, n, grow, -(PEG["root"] + extra), PEG["root"] + PEG["length"] + 2 * extra) for f in PEG["at"]]


# ---- the side parts, built for the right-hand side of the builder (+X) ----

def pen_holder(s, sep_y, key):
    """Two sections: slips in the big low one at the back, pens in the front one."""
    p0, p1, d, n = side_line(s)
    a_back = math.degrees(math.acos(-s["y_back"] / s["rim_out"]))
    with BuildSketch() as sk:
        with BuildLine():
            ThreePointArc((p0.X, p0.Y), pt(s["rim_out"], (s["rim_half"] + a_back) / 2), pt(s["rim_out"], a_back))
            Polyline(pt(s["rim_out"], a_back), (p1.X, p1.Y), (p0.X, p0.Y))
        make_face()
    fp = sk.sketch
    body = extrude(fp, BIG) & side_profile(s)
    inner = offset(fp, -WALL)
    y = sep_y
    for cell in (inner & poly([(-BIG, y + WALL / 2), (BIG, y + WALL / 2), (BIG, BIG), (-BIG, BIG)]),
                 inner & poly([(-BIG, -BIG), (BIG, -BIG), (BIG, y - WALL / 2), (-BIG, y - WALL / 2)])):
        cell = offset(offset(cell, -3.0), 3.0)  # nothing narrower than 6 mm, inside corners round
        if cell.area > 1.0:
            body -= Pos(0, 0, WALL) * extrude(cell, BIG)
    return rounded(body, key)


def flare(m, depth):
    """How much the charger pocket opens toward its mouth, so that printed upright it overhangs at most 45 degrees."""
    t, c = math.radians(m["tilt"]), math.cos(math.radians(m["overhang_max"]))
    most = 0.0
    for k in range(200):
        q = math.pi * 0.95 * k / 199
        A, B = math.cos(q) * math.cos(t), math.sin(t)
        R = math.hypot(A, B)
        lean = max(0.0, math.acos(c / R) - math.atan2(B, A)) if R > c else 0.0
        most = max(most, depth * math.tan(lean) / (1 + math.cos(q)))
    return 1.03 * most


def corner(prev, at, nxt, r, steps=8):
    """The points of a round of radius r in place of the corner prev - at - nxt."""
    c, a, b = Vector(*at, 0), (Vector(*prev, 0) - Vector(*at, 0)).normalized(), (Vector(*nxt, 0) - Vector(*at, 0)).normalized()
    half = math.acos(max(-1.0, min(1.0, a.dot(b)))) / 2
    centre = c + (a + b).normalized() * (r / math.sin(half))
    p, q = c + a * (r / math.tan(half)), c + b * (r / math.tan(half))
    a0, a1 = math.atan2(p.Y - centre.Y, p.X - centre.X), math.atan2(q.Y - centre.Y, q.X - centre.X)
    sweep = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return [(centre.X + r * math.cos(a0 + sweep * k / steps), centre.Y + r * math.sin(a0 + sweep * k / steps)) for k in range(steps + 1)]


def stand_frame(s, m):
    """Where a phone stand stands, how wide and how tall it is: all the name needs, without drawing the stand."""
    p0, p1, d, n = side_line(s)
    place = Pos(p0.X, p0.Y, 0) * Rot(0, 0, math.degrees(math.atan2(n.Y, n.X)))
    t = math.radians(m["tilt"])
    tt, ct = math.tan(t), math.cos(t)
    z0, r = m["shelf_z"], m["pocket_d"] / 2
    grip = m["press_len"] if m["press_d"] > 0 else 0.0
    a = flare(m, m["pocket_depth"] - grip)
    W = m["phone_clear"] + m["phone_width"] + m["outer_wall"]
    top_depth = (s["y_slope"] - p0.Y) / d.Y  # the flat top is as deep as the lamp's pillar top where they meet
    cap_z = s["pillar_z"]
    if m["rise"]:  # big phones: just tall enough for the charger at the phone's own MagSafe ring
        need_top = z0 + (m["center_height"] + r + 2 * a + m["top_margin"]) * ct
        need_wall = z0 + ((m["center_height"] + r) * math.sin(t) + m["pocket_depth"] * ct + m["behind_pocket"] - top_depth) / tt
        cap_z = max(cap_z, math.ceil(max(need_top, need_wall) * 2) / 2)
    return place, W, cap_z, top_depth


def phone_holder(s, m, base, key):
    """The phone faces the person behind the lamp and leans back 15 degrees. A MagSafe charger sits in a pocket in
    its face, its cable runs inside: in below the charger, down a tunnel, out of the bottom and back in a groove.
    Local frame: x out from the lamp's side wall, y along it from the front corner."""
    p0, p1, d, n = side_line(s)
    along = (p1 - p0).length
    place, W, cap_z, top_depth = stand_frame(s, m)
    t = math.radians(m["tilt"])
    tt, ct = math.tan(t), math.cos(t)
    z0, r = m["shelf_z"], m["pocket_d"] / 2
    grip = m["press_len"] if m["press_d"] > 0 else 0.0
    a = flare(m, m["pocket_depth"] - grip)
    x_c = m["phone_clear"] + m["phone_width"] / 2
    ch = min(m["center_height"], (cap_z - z0) / ct - r - 2 * a - m["top_margin"])
    y_f = (cap_z - z0) * tt + max(top_depth, 0.0)
    ch = min(ch, (y_f - m["pocket_depth"] * ct - m["behind_pocket"]) / math.sin(t) - r)

    def yb(x):  # the lamp's back line carried straight on, at local x
        return (s["y_back"] - p0.Y - x * n.Y) / d.Y

    rc, rf = 4.0, 10.0  # the outer corners as the printed stand has them: 11 and 8 straight steps
    outline = [(0.0, 0.0), (W - rf, 0.0)]
    outline += [(W - rf + rf * math.sin(math.pi / 22 * k), rf - rf * math.cos(math.pi / 22 * k)) for k in range(1, 12)]
    outline += corner((W, 0.0), (W, yb(W)), (0.0, yb(0.0)), rc)
    outline += [(0.0, yb(0.0))]
    kept = [outline[0]]
    for q in outline[1:]:
        if math.dist(q, kept[-1]) > 0.05:
            kept.append(q)
    plan = poly(kept)
    body = extrude(plan, cap_z)
    lean_cut = Pos(0, y_f, z0) * Rot(m["tilt"], 0, 0) * Box(4 * BIG, BIG, 4 * BIG, align=(Align.CENTER, Align.MIN, Align.CENTER))
    body -= lean_cut & (Pos(0, 0, z0) * Box(4 * BIG, 4 * BIG, BIG, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    body += extrude(plan, BIG) & (Pos(0, y_f + m["phone_gap"], 0) * Box(4 * BIG, BIG, z0 + m["lip_h"], align=(Align.CENTER, Align.MIN, Align.MIN)))
    lean = Pos(x_c, y_f, z0) * Rot(0, 0, 180) * Rot(90 - m["tilt"], 0, 0)  # Y' up the face, Z' out of it
    avoid = charger = None
    if m["magsafe"]:
        def circle(rad, y, z):
            return Wire([Edge.make_circle(rad, Plane(origin=(0, y, z), z_dir=(0, 0, 1)))])

        D, c = m["pocket_depth"], m["pocket_chamfer"]
        r0 = m["press_d"] / 2 if grip > 0 else r
        Df = D - grip
        pocket = lean * Solid.make_loft([circle(r0, ch, -Df), circle(r0 + a, ch + a, 0.0), circle(r0 + a, ch + a, D)], ruled=True)
        if grip > 0:  # a straight band at the floor: the charger presses in
            pocket += lean * Solid.make_loft([circle(r0, ch, -D), circle(r0, ch, -Df + 0.01)], ruled=True)
        k = 1 - c / Df
        pocket += lean * Solid.make_loft([circle(r0 + a * k, ch + a * k, -c), circle(r0 + a + c + 1.0, ch + a, 1.0)], ruled=True)
        pw, pt_ = m["plug_w"] + 2 * m["plug_clear"], m["plug_t"] + 2 * m["plug_clear"]
        deep, ar = pt_ + m["skin"], pw / 2
        o_top = ch - r + 1.5
        o_bot = o_top - 1.5 - (m["plug_len"] + 4.0) - ar
        run_bot = -(z0 + 2.0 + deep * math.sin(t)) / ct
        rise = deep - m["pocket_depth"]
        with BuildSketch(Plane.YZ) as prof:
            Polygon((o_bot, -deep), (o_top - rise, -deep), (o_top, -m["pocket_depth"]), (o_top, 1.0), (o_bot, 1.0), align=None)
        slab = lean * Pos(-pw / 2, 0, 0) * extrude(prof.sketch, pw)
        with BuildSketch() as arch:
            with Locations((0, o_bot + ar)):
                Circle(ar)
            with Locations((0, (o_bot + ar + o_top + 5.0) / 2)):
                Rectangle(pw, o_top + 5.0 - (o_bot + ar))
        opening = slab & (lean * Pos(0, 0, -deep - 1.0) * extrude(arch.sketch, deep + 3.0))
        with BuildSketch(Plane.XZ) as sec:
            with Locations((0, -deep + pt_ / 2)):
                RectangleRounded(pw, pt_, min(3.0, pt_ / 2 - 0.01))
        tunnel = lean * Pos(0, run_bot, 0) * extrude(sec.sketch, o_bot + ar + 1.0 - run_bot, dir=(0, 1, 0))
        zc_ = -deep + pt_ / 2
        exit_ = (lean * Pos(0, (-z0 - zc_ * math.sin(t)) / ct, zc_)).position
        gw, gh = m["groove_w"], z0 - m["groove_skin"]
        gx, gy = n.Y, d.Y
        with BuildSketch(Plane.XZ) as gs:
            with Locations((0, (gh - gw / 2 - 1.0) / 2)):
                Rectangle(gw, gh - gw / 2 + 1.0)
            with Locations((0, gh - gw / 2)):
                Circle(gw / 2)
        groove = Pos(exit_.X, exit_.Y, 0) * Rot(0, 0, math.degrees(math.atan2(d.Y, n.Y)) - 90) * extrude(gs.sketch, 2 * BIG, dir=(0, 1, 0))
        t1, t0 = max((y_f - 1.5 - exit_.Y) / gy, 0.0), -(pt_ / 2 + 1.5)
        with BuildSketch(Plane(origin=(exit_.X, exit_.Y, 0), x_dir=(gx, gy, 0), z_dir=(gy, -gx, 0))) as bend_s:
            Polygon((t0, -1.0), (t1, -1.0), (t1, gh), (t0, gh + t1 - t0), align=None)
        avoid = pocket + opening + tunnel + groove + extrude(bend_s.sketch, gw / 2, both=True)
        body -= avoid
        # The charger in its pocket, 0.6 mm proud of the face, and its cable down the opening below it. It goes in
        # straight out of the face; the rest of the cable is threaded down the tunnel and is not shown
        C = CHARGER
        cz, edge = -D + C["t"] / 2, ch - C["d"] / 2
        bought = Pos(0, ch, -D) * Cylinder(C["d"] / 2, C["t"], align=(Align.CENTER, Align.CENTER, Align.MIN))
        bought += Pos(0, edge - C["boot_len"] / 2 + 1.0, cz) * Rot(90, 0, 0) * Cylinder(C["boot_d"] / 2, C["boot_len"])
        bought += Pos(0, (edge + o_bot + ar) / 2, cz) * Rot(90, 0, 0) * Cylinder(C["cable_d"] / 2, edge - o_bot - ar)
        out = (place * lean * Pos(0, 0, 1)).position - (place * lean).position
        charger = (place * lean * bought, (round(out.X, 6), round(out.Y, 6), round(out.Z, 6)))
    spacer = None
    if m["spacer"] > 0:  # an L-shaped step that drops into the trough
        h, c = m["spacer"] * ct, 0.3
        y0, y1 = y_f - 5.0, y_f + m["phone_gap"] - c
        step = Pos(W / 2, y0, z0) * Box(W - 10.0, y1 - y0, h, align=(Align.CENTER, Align.MIN, Align.MIN))
        step += Pos(W / 2, y1 - 2.0, z0) * Box(W - 10.0, 2.0, h + m["lip_h"], align=(Align.CENTER, Align.MIN, Align.MIN))
        spacer = place * (step & (lean * Pos(0, 0, c) * Box(4 * BIG, 4 * BIG, BIG, align=(Align.CENTER, Align.CENTER, Align.MIN))))
    used = [i for i, f in enumerate(PEG["at"]) if f * along + PEG["width"] / 2 + PEG["clearance"] + 2.0 <= yb(0.0)]

    body = rounded(body, key)
    return place * body - base, used, spacer, charger


def text_widths(lines):
    """How wide each line is per millimetre of letter height, measured once for every stand."""
    widths = []
    for line in lines:
        with BuildSketch() as probe:
            Text(line, 10.0, font=NAME_FONT)
        widths.append(probe.sketch.bounding_box().size.X / 10.0)
    return widths


def name_cut(lines, widths, frame, mirrored, depth=0.8):
    """The name engraved on the stand's front, the side the visitor sees, reading correctly on either side: lines top
    to bottom, the block centred on the face by the letters' real outlines, the longest line filling the width."""
    place, W, cap_z, width = frame
    at = lambda x, y, z: (place * Pos(x, y, z)).position
    c, o = at(W / 2, 0, cap_z / 2), at(0, 0, 0)
    xd, out = at(1, 0, 0) - o, at(0, -1, 0) - o
    if mirrored:
        c, xd, out = Vector(-c.X, c.Y, c.Z), Vector(xd.X, -xd.Y, 0), Vector(-out.X, out.Y, 0)
    rel = [0.78 if k < len(lines) - 1 else 1.0 for k in range(len(lines))]  # the last line, the surname, biggest
    k = min(width / (w * r) for w, r in zip(widths, rel))
    sizes = [min(k, 11.0) * r for r in rel]
    gap = 0.45 * max(sizes)
    with BuildSketch() as block:
        z = 0.0
        for line, size in zip(lines, sizes):
            with Locations((0, z - size / 2)):
                Text(line, size, font=NAME_FONT)
            z -= size + gap
    bb = block.sketch.bounding_box()
    flat = Pos(-(bb.min.X + bb.max.X) / 2, -(bb.min.Y + bb.max.Y) / 2) * block.sketch
    return extrude(Plane(origin=c, x_dir=xd, z_dir=out) * flat, -depth)


def card_holder(s, base, key):
    """Facing the visitor: a low lip, a trough with a grooved floor and a backrest leaning 15 degrees, for cards on
    their long edge. Behind the backrest four pen pockets, up to the lamp's sloped top."""
    c = CARD_PEN
    p0, p1, d, n = side_line(s)
    along = (p1 - p0).length
    place = Pos(p0.X, p0.Y, 0) * Rot(0, 0, math.degrees(math.atan2(n.Y, n.X)))
    t = math.radians(c["tilt"])
    tt = math.tan(t)
    W, fz, r = c["width"], c["floor"], c["fillet"]

    def yb(x):
        return (s["y_back"] - p0.Y - x * n.Y) / d.Y

    with BuildSketch() as sk:
        Polygon((0.0, 0.0), (W, 0.0), (W, yb(W)), (0.0, yb(0.0)), align=None)
        fillet(sk.vertices().filter_by(lambda v: abs(v.X - W) < 1e-6 and abs(v.Y) < 1e-6), 10.0)
        fillet(sk.vertices().filter_by(lambda v: abs(v.X - W) < 1e-6 and v.Y > 1.0 and abs(v.Y - yb(W)) < 1e-6), 4.0)
    plan = sk.sketch
    lip_t, lip_h = c["lip_t"], c["lip_h"]
    yA = lip_t + c["trough"]  # the backrest's foot: the cards rest here
    H = 400.0

    def face_y(z):
        return yA + (z - fz) * tt

    def back_y(z):
        return face_y(z) + c["slab"] / math.cos(t)

    with BuildSketch(Plane.YZ) as ps:
        Polygon((0.0, 0.0), (BIG, 0.0), (BIG, H), (face_y(H), H), (yA, fz), (lip_t, fz), (lip_t, lip_h), (0.0, lip_h), align=None)
        fillet(ps.vertices().filter_by(lambda v: abs(v.Y - fz) < 1e-6 and 0 < v.X < BIG - 1), r)
    body = extrude(ps.sketch, W) & extrude(plan, BIG)
    with BuildSketch(Plane.YZ) as cs:
        Polygon((back_y(WALL), WALL), (BIG, WALL), (BIG, H), (back_y(H), H), align=None)
    region = offset(plan, -WALL)
    k = c["pockets"]
    cw = (W - (k + 1) * WALL) / k
    for i in range(k):  # equal pen pockets side by side, all their upright corners round
        x0 = WALL + i * (cw + WALL)
        xa, xb = (-BIG if i == 0 else x0), (BIG if i == k - 1 else x0 + cw)
        cell = offset(offset(region & poly([(xa, -BIG), (xb, -BIG), (xb, BIG), (xa, BIG)]), -c["pocket_r"]), c["pocket_r"])
        body -= extrude(cs.sketch, BIG, both=True) & extrude(cell, BIG)
    body = body & (place.inverse() * side_profile(s))  # never above the lamp's own top
    gw, gd, pitch = c["groove_w"], c["groove_d"], c["groove_pitch"]
    f0, f1 = lip_t + r, yA - r
    k = int((f1 - f0 - gw) // pitch) + 1
    y0 = (f0 + f1) / 2 - (k - 1) * pitch / 2
    g_end = W - c["groove_stop"]
    for i in range(k):
        body -= Pos(-1.0, y0 + i * pitch - gw / 2, fz - gd) * Box(g_end + 1.0, gw, gd + 1.0, align=(Align.MIN, Align.MIN, Align.MIN))
    used = [i for i, f in enumerate(PEG["at"]) if f * along + PEG["width"] / 2 + PEG["clearance"] + 2.0 <= yb(0.0)]
    body = rounded(body, key)
    return place * body - base, used


def side_part(kind, size, s, base, bodies):
    spacer = charger = None
    if kind == "pens":
        part, used = pen_holder(s, PEN_SEP_Y[size], f"pens{size}"), range(len(PEG["at"]))
    elif kind == "cards":
        part, used = card_holder(s, base, f"cards{size}")
    else:
        part, used, spacer, charger = phone_holder(s, {**MAGSAFE, **PHONES[kind]}, base, f"{kind}{size}")
    for i in used:
        part += bodies[i]
    return part, spacer, charger


def build(p):
    size = min(max(int(round(p["size"])), 0), len(SIZES) - 1)
    g = LITHOS[size]
    s = layout(g, size == 1)
    base = lamp_base(s)
    litho = Pos(0, 0, s["slot_floor_z"]) * extrude(band(g["inner_radius"], g["inner_radius"] + g["thickness"], g["arc_degrees"] / 2), g["height"])
    # The lithophane slides into its slot with 0.15 mm on every side, and the side parts are pressed onto their pegs
    # With a photo, Open Maker puts the photo's panel in the place of this plain band: the same arc, height and slot
    relief = {"style": "curved", "inner_radius": g["inner_radius"], "arc": g["arc_degrees"], "height": g["height"],
              "thick": g["thickness"], "thin": 0.8, "z": s["slot_floor_z"]}
    parts = {"Lamp base": None,  # drawn last, but first in the list
             "Lithophane": {"shape": litho, "relief": relief, "on": "Lamp base", "opens": {"up": 40}, "fit": "slide", "group": "Lamp", "colour": WHITE,
                            "locked": LOCKED, "print": LITHO_PRINT}}
    # The puck stands on edge in its cradle, its lens towards the picture
    puck = Pos(0, 0, s["zc"]) * Cylinder(PUCK["diameter"] / 2, PUCK["thickness"], rotation=(90, 0, 0))
    puck -= Pos(0, -PUCK["thickness"] / 2, s["zc"]) * Cylinder(PUCK["lens"] / 2, 1.6, rotation=(90, 0, 0))
    # It drops into its cradle from above, once the lamp is put together
    parts["Puck light"] = {"shape": puck, "bought": "Battery LED puck light, 71 mm", "colour": "#f4f4f2", "on": "Lamp base", "opens": {"up": 40}, "group": "Lamp",
                           "when": {"lamp": 1}}
    bodies = pegs(s, PEG["fit"], 0.0)
    n = side_line(s)[3]  # the side parts go onto their pegs at right angles to the slanted side walls
    # Left and right as seen from behind the lamp. The builder's +X is that person's left
    for kind in KINDS[size]:
        part, spacer, charger = side_part(kind, size, s, base, bodies)
        for side, mirrored in (("left", False), ("right", True)):
            name = f"{side.capitalize()}: {TITLES[kind]}"
            shape = mirror(part, Plane.YZ) if mirrored else part
            way = {"along": [-n.X if mirrored else n.X, n.Y, 0.0], "by": 40}
            parts[name] = {"shape": shape, "on": "Lamp base", "opens": way, "when": {"lamp": 1, side: SHOWN_BY[kind]},
                           "fit": "press", "group": f"{side.capitalize()} side", "label": LABELS[kind], "colour": WHITE, "print": SIDE_PRINT}
            if charger is not None:  # bought: it presses into its pocket once the stand is on
                (x, y, z) = charger[1]
                parts[f"{side.capitalize()}: MagSafe charger{', big phones' if kind == 'big' else ''}"] = {
                    "shape": mirror(charger[0], Plane.YZ) if mirrored else charger[0], "bought": "Apple MagSafe charger",
                    "on": name, "opens": {"along": [-x if mirrored else x, y, z], "by": 30}, "when": {"lamp": 1, side: SHOWN_BY[kind]},
                    "group": f"{side.capitalize()} side", "label": "MagSafe charger", "colour": "#ededed"}  # white, as it is
            if spacer is not None:
                parts[f"{side.capitalize()}: Phone spacer"] = {"shape": mirror(spacer, Plane.YZ) if mirrored else spacer, "on": name,
                                                               "opens": {"up": 30}, "when": {"lamp": 1, side: SHOWN_BY[kind]},
                                                               "group": f"{side.capitalize()} side", "label": "Phone spacer", "colour": WHITE}
    # The side parts are cut by the lamp before its rounding: where they touch it, nothing is rounded anyway
    holed = rounded(base, f"lamp{size}")
    # The lamp is the same on both sides, so it is its right half and that half mirrored. The kernel rounds the left
    # front corner a little differently, and that corner would leave hairline gaps in the finest mesh
    half = holed & (Pos(BIG / 2, 0, 0) * Box(BIG, 2 * BIG, 2 * BIG))
    holed = (half + mirror(half, Plane.YZ)).clean()
    holes = pegs(s, PEG["clearance"], 0.4)
    for h in holes + [mirror(h, Plane.YZ) for h in holes]:
        holed -= h
    parts["Lamp base"] = {"shape": holed, "group": "Lamp", "colour": WHITE, "when": {"lamp": 1}}
    return parts


STANDS = {TITLES[kind]: kind for kind in ("phone", "magsafe", "big", "universal")}


def finish(name, shape, p):
    """The name on a phone stand that is shown; every other part stays as it is."""
    side, _, title = name.partition(": ")
    lines = [line.strip() for line in p["name"].split("/") if line.strip()][:2]
    if title not in STANDS or not lines:
        return shape
    size = min(max(int(round(p["size"])), 0), len(SIZES) - 1)
    place, W, cap_z, _depth = stand_frame(layout(LITHOS[size], size == 1), {**MAGSAFE, **PHONES[STANDS[title]]})
    return shape - name_cut(lines, text_widths(lines), (place, W, cap_z, W - 2 * 10.0 - 4.0), side == "Right")  # inside its 10 mm front corners
