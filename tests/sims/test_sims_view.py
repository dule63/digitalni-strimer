"""Racun gde je predmet na ekranu (R2.2b, hands/view.py): projekcija, sigurni deo ekrana, ucenje iz pogotka."""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hands import view  # noqa: E402
from simsbot.hands.screen import Rect  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def near(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


RECT = Rect(0, 0, 1920, 1200)
CX, CY = 960, 600
POSE = view.Pose((0.0, 10.0, -10.0), (0.0, 0.0, 0.0))   # kamera iza i iznad, gleda koso nadole
F = 1300.0

print("\n== Pose iz stanja ==")
check("ispravno", view.Pose.from_state({"camera": [0, 10, -10], "target": [0, 0, 0]}), POSE)
check("bez kamere", view.Pose.from_state(None), None)
check("los oblik", view.Pose.from_state({"camera": [0, 10], "target": [0, 0, 0]}), None)
check("kamera u tacki gledanja", view.Pose.from_state({"camera": [1, 1, 1], "target": [1, 1, 1]}), None)
check("tekst umesto broja", view.Pose.from_state({"camera": ["a", 1, 1], "target": [0, 0, 0]}), None)

print("\n== projekcija ==")
check("tacka gledanja je sredina ekrana", view.project(POSE, (0, 0, 0), RECT, F), (CX, CY))
left_x = view.project(POSE, (2, 0, 0), RECT, F)[0]
right_x = view.project(POSE, (-2, 0, 0), RECT, F)[0]
check("x osa igre: -x je desno na ekranu (bez ogledala)", (right_x > CX, left_x < CX), (True, True))
check("ogledalo okrece levo-desno", view.project(POSE, (-2, 0, 0), RECT, F, mirror=-1)[0] < CX, True)
check("visa tacka je vise na ekranu", view.project(POSE, (0, 1, 0), RECT, F)[1] < CY, True)
check("dalja tacka (napred) je vise na ekranu", view.project(POSE, (0, 0, 3), RECT, F)[1] < CY, True)
check("iza kamere: nema je na ekranu", view.project(POSE, (0, 10, -15), RECT, F), None)
offset_rect = Rect(100, 50, 1920, 1200)
check("prozor nije u uglu ekrana: tacka gledanja je njegova sredina", view.project(POSE, (0, 0, 0), offset_rect, F),
      (1060, 650))

print("\n== sigurni deo ekrana ==")
check("sredina", view.in_safe(RECT, CX, CY), True)
check("blizu ivice (kamera bi krenula)", view.in_safe(RECT, 40, CY), False)
check("panel dole desno", view.in_safe(RECT, 1700, 1000), False)
check("portret dole levo", view.in_safe(RECT, 200, 1000), False)
check("dugmad gore desno", view.in_safe(RECT, 1700, 40), False)
check("gore levo panel", view.in_safe(RECT, 200, 200), False)
check("ispod sredine, van panela", view.in_safe(RECT, 960, 900), True)
check("sredisnji deo: tu kamera dovodi metu", (view.in_comfort(RECT, CX, CY), view.in_comfort(RECT, 1780, 560), view.in_safe(RECT, 1780, 560)),
      (True, False, True))

print("\n== ucenje iz pogotka ==")
for mirror in (1, -1):
    hit = view.project(POSE, (-3, 0.9, 2), RECT, F, mirror=mirror)
    check("ogledalo %+d se prepozna iz pogotka" % mirror, view.mirror_from_hit(POSE, (-3, 0.9, 2), hit, RECT), mirror)
    check("zizna daljina iz pogotka (%+d)" % mirror, near(view.focal_from_hit(POSE, (-3, 0.9, 2), hit, RECT, mirror), F, F * 0.005), True)
straight = view.project(POSE, (0, 0.5, 1), RECT, F)
check("tacka skoro na sredini po x: zizna se ne uci", view.focal_from_hit(POSE, (0, 0.5, 1), straight, RECT, 1), None)
check("ni ogledalo", view.mirror_from_hit(POSE, (0, 0.5, 1), straight, RECT), None)
check("besmislena zizna (pogodak na pogresnoj strani) se odbacuje",
      view.focal_from_hit(POSE, (-3, 0, 2), (CX - 300, CY), RECT, 1), None)
hit = view.project(POSE, (-3, 0.9, 2), RECT, F)
check("visina klika iz pogotka (frizider ~0.9 m)", near(view.lift_from_hit(POSE, (-3, 0, 2), hit, RECT, F), 0.9, 0.01), True)
check("besmislena visina se odbacuje", view.lift_from_hit(POSE, (-3, 0, 2), (hit[0], -5000), RECT, F), None)

print("\n== obrnuto: piksel -> tacka igre na zadatoj visini ==")
for mirror in (1, -1):
    pixel = view.project(POSE, (-3, 0.9, 2), RECT, F, mirror=mirror)
    back = view.unproject_to_height(POSE, pixel, RECT, F, mirror, 0.9)
    check("vraca istu tacku (%+d)" % mirror, tuple(round(v, 1) for v in back), (-3.0, 0.9, 2.0))
check("visina iznad kamere u pikselu ispod horizonta: nema preseka",
      view.unproject_to_height(POSE, (CX, CY + 200), RECT, F, 1, 50.0), None)

print("\n== pomeranje kamere: gde je meta u odnosu na tacku gledanja ==")
forward, right = view.ground_offset(POSE, (0, 0, 5))
check("napred (u pravcu kamere)", (round(forward, 2), round(right, 2)), (5.0, 0.0))
forward, right = view.ground_offset(POSE, (-4, 0, 0))
check("desno na ekranu", (round(forward, 2), round(right, 2)), (0.0, 4.0))
forward, right = view.ground_offset(POSE, (-4, 0, 0), mirror=-1)
check("desno u ogledalu je levo", round(right, 2), -4.0)

print("\n== bez polozaja kamere: mapa pod -> ekran iz hovera ==")
floor_points = [(0.0, 0.0, 0.0), (-2.0, 0.0, 0.5), (1.0, 0.0, 2.0), (-1.0, 0.0, -1.5)]
for mirror in (1, -1):
    pairs = [(view.project(POSE, point, RECT, F, mirror), point) for point in floor_points]
    matrix, offset = view.ground_map(pairs[:2], mirror)
    back = [tuple(int(round(v)) for v in matrix @ (point[0], point[2]) + offset) for _, point in pairs[:2]]
    check("dve tacke (%+d): mapa ih vraca tacno" % mirror, back, [pixel for pixel, _ in pairs[:2]])
    check("dve tacke (%+d): smer obrtanja kao ogledalo" % mirror,
          bool(matrix[0][0] * matrix[1][1] - matrix[0][1] * matrix[1][0] > 0), mirror > 0)
    matrix, offset = view.ground_map(pairs[:3], mirror)
    guess = matrix @ (-1.0, -1.5) + offset
    real = pairs[3][0]
    check("tri tacke (%+d): cetvrta tacka poda blizu prave (perspektiva)" % mirror,
          bool(abs(guess[0] - real[0]) < 40 and abs(guess[1] - real[1]) < 40), True)
check("jedna tacka: nema mape", view.ground_map(pairs[:1]), None)
check("dve iste tacke: nema mape", view.ground_map([pairs[0], pairs[0]]), None)
matrix, _ = view.ground_map([(view.project(POSE, p, RECT, F), p) for p in floor_points[:3]], 1)
up = view.project(POSE, (0.0, 0.0, 0.0), RECT, F)[1] - view.project(POSE, (0.0, 0.9, 0.0), RECT, F)[1]
check("visina iz skracenja dubine (0.9 m)", abs(view.height_px(matrix, 0.9) - up) < 0.25 * up, True)

print("\n== hover: gde je kursor bio na putanji ==")
start, end = (250, 300), (1600, 500)        # putanja prolazi iznad sredine ekrana
path = [(int(round(start[0] + (end[0] - start[0]) * i / 200)), int(round(start[1] + (end[1] - start[1]) * i / 200)))
        for i in range(201)]
for mirror in (1, -1):
    marks = [40, 100, 170]         # igra javi hover kad kursor ude u nesto: na ovim tackama putanje
    points = [view.unproject_to_height(POSE, path[i], RECT, F, mirror, 0.0) for i in marks]
    found, side, sure = view.locate_on_path(POSE, points, path, RECT, mirror=-mirror)
    check("ogledalo %+d se prepozna iz redosleda hovera (pamcenje kaze suprotno)" % mirror, (side, sure), (mirror, True))
    check("pikseli hovera su tacke putanje (ne kraj pokreta)",
          all(abs(found[k][0][0] - path[i][0]) <= 2 and abs(found[k][0][1] - path[i][1]) <= 2 for k, i in enumerate(marks)),
          True)
    check("i zizna iz njih", all(abs(row[1] - F) < 0.01 * F for row in found), True)
check("tacka ispod sredine, a putanja ide iznad: nista", view.locate_on_path(POSE, [(-3.0, 0.0, -5.0)], path, RECT), None)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
