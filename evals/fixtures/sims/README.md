# Golden simulations

Hand-written test fixtures, not model output. No model has produced any of these files.

Three mechanics widgets that validate the sandbox (spec Phase 7, task 5). They are not shipped as
the product path. Each file has the layout of every fixture (`<concept>/<job>.<subject>.json`, see
`../README.md`): its one reply is a complete `SimSpec` with the widget's HTML, its controls,
invariants and a reference case.

| File | Physics | Reference values from |
|---|---|---|
| `maker.pendulum.json` | Simple pendulum, RK4 with a fixed step | Small-angle solution `theta0 cos(sqrt(g/L) t)` and `g L (1 - cos theta0)` |
| `maker.projectile.json` | Projectile without drag, exact for constant gravity | `x = v cos(a) t`, `y = v sin(a) t - g t^2 / 2`, range `v^2 sin(2a) / g` |
| `maker.collision.json` | Two carts, one elastic collision | Conservation of momentum and energy for `m1 = 1`, `m2 = 2` |

`provenance` names no model: `model_id` is `hand-written`.
