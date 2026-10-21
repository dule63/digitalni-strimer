# Plan izrade: kursor kao ruka čoveka (popravka R2.0)

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`).

## Cilj

Korisnik je u igri video da kursor „random se treska i pomalo pomera" i rekao
da to ne liči na čoveka. Dogovoren novi opis (2026-10-22):

- Ka cilju: blaga kriva, sporiji početak i kraj, dalji cilj traje duže ali ne
  srazmerno, kod dugih pokreta ponekad mali prelet pa ispravka, kratka zastanak
  pre klika. **Bez drhtanja** — putanja je glatka.
- Dok se čeka: kursor **stoji potpuno mirno**. Ponekad (na 20–60 s) jedan miran
  pokret sa razlogom — do Sima, do potrebe koja opada, ili do sata — i tamo
  ostane. Nikad ne klikne, ne skroluje, ne ide uz ivicu.
- Kad igrač uzme miš: kao sada (stanu, nastave posle 10 s mira; kursor van
  igre se ne dira).

## Global Constraints

- Python iz `.venv`; komentari na srpskom, ASCII bez dijakritika.
- Testovi: `.venv\Scripts\python.exe tests\sims\run_all.py hands windows`; pun
  `run_all.py` pre commita (`m2`, `m3` padaju i na `main` — poznato).
- Ništa u testovima ne pomera pravi miš.
- Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Bez push-a.

### Task 1: Bez drhtanja, mirno čekanje

- `src/simsbot/hands/input.py`: `mouse_path(..., jitter=False, ...)` — drhtanje
  je podrazumevano isključeno, a `Hands.move_to` ga više ne uključuje (kod za
  drhtanje može da se obriše zajedno sa testovima koji ga proveravaju, ili da
  ostane iza `jitter=True` bez ijednog korisnika — izaberi brisanje ako ništa
  drugo ne zove `jitter=True`). Prelet, krive i brzina ostaju.
- Pre klika zastanak ostaje kakav jeste (`click`: 0.06–0.16 s).
- `src/simsbot/hands/idle.py`:
  - izbaci sitno drhtanje u mestu (sve što radi pomeraj 1–3 px) i zonu `"near"`;
  - pokret sa razlogom na svakih `20.0`–`60.0` s (nasumično u tom opsegu);
  - zone i težine: `"sim"` `(0.40, 0.60, 0.35, 0.60)` 0.5, `"needs"`
    `(0.72, 0.92, 0.80, 0.93)` 0.3, `"clock"` `(0.04, 0.18, 0.84, 0.95)` 0.2;
  - pokret sporiji `1.4`–`2.0` puta, bez preleta; cilj u prozoru uvučenom 60 px
    (kao sada); sve ostalo što je dodato u popravci posle pregleda ostaje
    (kursor van prozora se ne dira, ulazak spolja bez skoka).
  - između pokreta `step()` ne pomera kursor nimalo (samo čeka i proverava igrača).
- Testovi u `tests/sims/test_sims_hands.py`:
  - za 600 s simuliranog vremena: broj pokreta 10–30; nijedan pomeraj kraći od
    20 px (nema sitnog pomeranja); nema `down/up/wheel/key/char`;
  - posle pokreta kursor stoji: između dva pokreta nema nijednog `move` događaja;
  - putanja `mouse_path` za isti seed je glatka (bez drhtanja): odstupanje od
    osnovne krive 0 (ili uklonjeni testovi drhtanja ako je kod obrisan);
  - postojeći testovi preleta, igrača i ivica i dalje prolaze.
- `scripts/hands_probe.py` docstring i `docs/sims-plan.md` (deo „Živ kursor" i
  tabela odluka): opis prema novom dogovoru (bez drhtanja, mirno čekanje,
  pokret na 20–60 s), uz napomenu „izmena 2026-10-22 posle probe u igri".
