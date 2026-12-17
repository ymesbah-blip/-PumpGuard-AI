# Reference pump: Baker Hughes Centrilift 538FLEXPump15

PumpGuard keeps one real ESP stage as a **reference**: the published data of the Baker Hughes
Centrilift 538FLEXPump15. It is used to check that model curves sit in a realistic range. It is
not a fitted curve, and nothing in PumpGuard has been tested on this pump.

Source: [Centrilift 538FLEXPump15 pump specification sheet](https://dam.bakerhughes.com/m/278b5aa0c17a1983/original/Centrilift-538FLEXPump15-pump-spec.pdf)
(Baker Hughes, © 2020). Only the printed values below are used. No points were read off the
plotted curve, and the sheet itself is not included in this repository.

## Status and rights (decision D-59)

- **Cited, not licensed.** The values below are quoted, with attribution, from the
  manufacturer's public data sheet. They are not covered by the project's MIT licence and
  the project grants no licence for them. The data sheet is © 2020 Baker Hughes Company,
  all rights reserved; product names and trademarks belong to their owners. Nothing here
  implies endorsement by the manufacturer.
- **No curves.** Only the printed BEP values and flow ranges are recorded. The performance
  curves on the sheet are not reproduced, digitised or fitted, and no file in this
  repository contains points read from them.
- **No validation.** These are bench values for one stage in water. PumpGuard has not been
  tested on this pump, and no result in this repository is an experimental or field
  validation on it.
- **Narrow exception.** D-59 allows the manufacturer and model names and these published
  specifications only in this document, `pumpguard.references`, its tests, and the README,
  CHANGELOG and NOTICE paragraphs that link here. Everything else in D-41 is unchanged: the
  Phase B manufacturer calibration (PB-G0b, B2, PB-G2, PB-G3, B6) stays blocked, and no
  Phase B, Phase C or twin code uses these values.

## Recorded values (one stage, 60 Hz, 3,500 rpm, specific gravity 1.0)

| Quantity | Data sheet | SI, as stored |
| --- | --- | --- |
| Series, outer diameter | 538, 5.38 in | 0.1367 m |
| Stage geometry | mixed-flow | |
| Flow at BEP | 1,650 bbl/d | 3.036 × 10⁻³ m³/s |
| Head per stage at BEP | 55.8 ft | 17.01 m |
| Brake power per stage at BEP | 1.2 bhp | 894.8 W |
| Efficiency at BEP | 56.4 % | 0.564 |
| Standard operating range | 800–2,250 bbl/d | 1.472–4.140 × 10⁻³ m³/s |
| SSD option range | 200–2,250 bbl/d | 0.368–4.140 × 10⁻³ m³/s |

The numbers are self-consistent: ρgQH / P at the BEP gives about 0.566, against the printed
0.564. The gap comes from rounding the power to 1.2 bhp.

## Use

```python
from pumpguard.references import CENTRILIFT_538FLEXPUMP15, compare_curve_to_spec

result = compare_curve_to_spec(my_curve, CENTRILIFT_538FLEXPUMP15)
print(result.summary())
```

`compare_curve_to_spec` scales the model curve to 3,500 rpm with the affinity laws and reports
the model head (and efficiency, if the curve has brake-power data) at the published BEP flow,
as a ratio to the published values. It also says whether the curve covers the published
operating range.

## Limits

- A BEP is one bench point in water. It says nothing about viscosity, free gas, wear or how a
  stage behaves in a well.
- With only a BEP and a range, the full head-flow curve is unknown. PumpGuard does not
  reconstruct it.
- 50 Hz values are not recorded.
