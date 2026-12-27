# Tasks: cart-before-lookup

Tests first: each group's stack tests (WebKit) are written and seen to fail
before the code. One PR.

## 1. The scan result

- [ ] 1.1 Tests: every scenario of "An ISBN with no copy can be put in the cart"
      and "In the cart before it is looked up".
- [ ] 1.2 `scan.js`, `app.js`: 「カゴに入れる」 and 「カゴの中 ✓」 on a result
      with no copy, and the verdict read from the board (design D1 to D3).

## 2. The line becomes the copy

- [ ] 2.1 Tests: every scenario of "An ISBN-only line gives way to its copy",
      and a price being typed when it happens.
- [ ] 2.2 `cart.js`, `app.js`: the replacement after a refresh (design D4).

## 3. Finish

- [ ] 3.1 `mise run shop:version`; `mise run check` and the stack tests pass.
- [ ] 3.2 Scenario → test table on the change issue (#548).
- [ ] 3.3 Owner deploys from the laptop (`deploy:sync`).
- [ ] 3.4 Gate 4: owner tries it on the iPhone.
