"""Ruke i oci: LUMI igra pravim misem i tastaturom (docs/sims-plan.md, faza R).

input.py  - ruke: mis, tockic, tasteri, kucanje (Windows SendInput)
idle.py   - mirno cekanje kursora, retko jedan pokret (samo pomeranje, nikad klik)
screen.py - oci: slika prozora igre, citanje teksta sa nje, nalazenje teksta
win.py    - zajednicki Windows pozivi (koji prozor je u prvom planu, pravi pikseli)

Ruke rade vidljivo, a mod proverava: sta je igra stvarno primila zna se iz moda,
ne sa ekrana.
"""
