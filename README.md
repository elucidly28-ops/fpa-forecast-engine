# FP&A Forecasting and Scenario Engine

**Educational, not investment advice.** All default drivers are sample
assumptions for an invented subscription business. They are not a real
company, not a benchmark and not a forecast you should act on.

A driver-based 12-month profit and loss model with three scenarios
(Worst, Base, Best), a tornado sensitivity chart, budget-versus-actual
variance with exception flags, a rolling forecast, Monte Carlo, a
flexible budget, break-even and a headcount plan. Built from Project 3 of
"3 Finance Projects for Your Resume: Complete Build Guide".

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open the URL that Streamlit prints (default `http://localhost:8501`).

Run the tests:

```bash
.venv/bin/python -m pytest tests -q
```

The pure maths lives in `fpa.py`. The page is `app.py`. Styling is in
`ui_theme.py` and `ui_charts.py`.

## Sample numbers (default drivers)

| Scenario | Revenue | EBIT | Net income | Exit customers |
|---|---|---|---|---|
| Worst | 502,923 | -83,531 | -83,531 | 784.7 |
| Base  | 653,169 | 27,653  | 20,264  | 1,126.8 |
| Best  | 818,204 | 139,737 | 110,123 | 1,511.1 |

- Top profit lever: ARPU, plus or minus 10% moves annual EBIT by 37,884.
- Simulated actuals: revenue 651,818, COGS 214,226 (9.3% over budget),
  EBIT 7,744 (72% under budget). Twenty-one exception flags.
- Rolling forecast with four closed months: revenue 652,217, EBIT 26,801.
- Monte Carlo (2,000 runs): P10 -1,897, P50 27,455, P90 57,493,
  probability of a loss 11.7%.
- Break-even: April 2027 (month 4), 1,005 customers needed against 1,041
  in plan.

## Formulas

Customer base, month t (1 to 12):

```
Customers_t = Customers_{t-1} * (1 + growth - churn)
```

Seasonality `s_t` is normalised to average 1.000 before use, so it moves
revenue between months but never changes the annual total:

```
s_t = w_t / mean(w_1..w_12)
Revenue_t = Customers_t * ARPU_t * s_t
ARPU_t = ARPU * (1 + price_rise)   if t >= price_rise_month else ARPU
COGS_t = Revenue_t * cogs_pct
Gross profit_t = Revenue_t - COGS_t
Opex_t = fixed_opex_t + Revenue_t * variable_opex_pct
EBIT_t = Gross profit_t - Opex_t
Tax_t = EBIT_t * tax_rate   if EBIT_t > 0 else 0
Net income_t = EBIT_t - Tax_t
```

Fixed opex grows monthly at `opex_growth`. When the headcount plan is
active, fixed opex is the sum of role salaries from each hire month,
still grown at `opex_growth`.

Variance:

```
Variance = Actual - Budget
Variance % = (Actual - Budget) / Budget
```

Revenue and profit are favourable when higher; costs are favourable when
lower. Variance % is not defined when the budget is zero.

Exception flag: a line-month is flagged when the adverse variance is
strictly more than 5% of the budget. The 5% test uses a tolerance of
1e-9 on the ratio.

Flexible budget:

```
COGS flexed = Actual revenue * budgeted COGS %
COGS volume = Flexed - Budget
COGS efficiency = Actual - Flexed

Opex flexed = Budget fixed opex + Actual revenue * budgeted variable opex %
Opex volume = (Actual revenue - Budget revenue) * budgeted variable opex %
Opex efficiency = Actual opex - Flexed
```

Rolling forecast: actuals replace the budget for the first `n` closed
months; the budget stays for the open months. Tax and net income use
actual columns when present, otherwise they are recalculated from actual
EBIT at the scenario tax rate. Customers stay on plan unless the actuals
include a Customers column.

Monte Carlo: monthly growth, churn and ARPU are drawn from independent
normal distributions around the Base drivers, clipped at zero. The same
forecast maths runs for each draw. Report P10, P50, P90 and the share of
runs with negative annual EBIT. Tax is zero on losses. Same seed gives
the same range.

Break-even:

```
Customers needed_t = fixed opex_t / (ARPU_t * season_t * (1 - cogs_pct - variable_opex_pct))
```

Not reachable when contribution per customer is zero or negative.

## Thresholds and guards

- Churn may be above growth by default. That models a shrinking book
  (the Worst scenario has churn 3% against growth 1% and exits 784.7
  customers). The `driver_warnings` function flags it. Strict rejection is
  available with `validate_drivers(..., allow_shrinking=False)` and
  `forecast(..., allow_shrinking=False)`, and is tested.
- Negative growth or churn is rejected.
- ARPU must be above zero.
- Tax rate must be between 0 and 1.
- COGS % must be between 0 and 1.
- Fixed opex must not be zero.
- Price-rise month must be between 1 and 12.
- Seasonality weights must be 12 numbers. They are normalised to average
  1.000 and a note is shown when normalisation changes them.
- Actuals must be 1 to 12 consecutive rows starting 2027-01. Missing
  months, wrong columns, negative revenue, COGS or opex, and negative
  customer counts are rejected.
- `n_actual` (closed months) must be an integer from 1 to 11. Zero and 12
are rejected. When actuals cover fewer months than requested, the
model uses the months that exist.
- Full-year variance needs 12 months of actuals; otherwise it falls back
  to closed months with a note.
- Zero budget gives no variance percentage and is never flagged.
- Monte Carlo runs: 1,000, 2,000 or 5,000. Seed 1 to 9,999.

## Weatch outs

- Exception flags show size, not cause. A COGS flag can come from volume,
  mix, supplier price, waste or booking timing.
- The 5% rule is a filter, not a judgement. Read the dollar variance too.
- Higher sales bring higher variable costs. The flexible budget separates
  volume from efficiency. Only the efficiency part is a true overspend.
- Timing can fake a flag. A bill booked a month)yªÛHØ[ˆ™]™\œÙH™^ˆ[Û‚‹H^›YÙÈ›ÛİÈ›Ùš]ˆ^H\™H›İ[ˆ[™\[™[Ü\˜][™È›Ø›[K‚‹HYÙ]ÈØ[ˆ™Hİ[HÜˆYY‚‹H›YÜÈÈ›İÚİÈØ\Úˆ™XÙZ]˜X›\Ë^XX›\ËØ\^Ú\›ˆ[™˜Ø\İÛY\ˆÛÚÜÈ\™Hİ]ÚYH\È[Ù[‚‹H™\›ÈYÙ]YX[œÈ›È\˜Ù[YÙK‚‹HØ[\HXİX[È\™H[™[Yˆ™\XÙH[HÚ]™X[]H™Y›Ü™H[İB˜ÛZ[HH˜\šX[˜ÙK‚‚ˆÈÈ[Ù[[Z]Â‚‹H^\ÈÚ\™ÙYÛ›HÛˆÜÚ]]™HP’UˆÜÜÙ\ÈÙ]›È^™Y[™[™›Â›ÜÜÈØ\œKY›ÜØ\™‚‹HHšXÙHš\ÙHÙ\È›İÚ[™ÙHÚ\›‹ˆ™X[šXÙHš\Ù\ÈÙ[ˆÜÙB˜İ\İÛY\œË‚‹HÚ\›ˆ\ÈÛ™HÛÛœİ[˜]Kˆ™X[Ú\›ˆ\[™ÈÛˆÛÚÜYÙH[™[‹‚‹Hš]™\œÈ\™H]\›Z[š\İXÈ^Ù\[ˆH[ÛHØ\›ËÚXÚ\Ù\Âš[™\[™[›Ü›X[˜]ÜÈ\›İ[™H˜\ÙHš]™\œË‚‹HÙX\ÛÛ˜[]H\È›]
H\ÚYÛŠH›ÜˆH™X[\İØÚÈY][Û‹‚‹HXZÛÈš[˜[˜ÙH]H\È\Ë\™\ÜY›ÜˆH]\İÛÛ\]Hš\ØØ[YX\‹‚‹H›È\ØÛİ[YØ\Ú›İÈÜˆ˜[[˜ÙHÚY][˜[\Ú\Ë‚‹H\ÙY›ÜˆYXØ][Û˜[[™[[È\œÜÙ\ÈÛ›K‚‚ˆÈÈ\Ş[Y[‚‘\ŞHÛˆİ™X[[]ÛİY
œ™YHY\ŠN‚‚ŒKˆ\Ú\È™\ÈÈÚ]X‹‚Œ‹ˆÛÈÈÜİ™X[[]š[×JÎ‹ËÜİ™X[[]š[ÊHOˆ“™]È\ˆKOˆÚYÛˆ[ˆÚ]Ú]X‹‚ˆËˆÙ[Xİ\È™\ÜÚ]ÜKXZ[ˆœ˜[˜Ú\œX\ÈHXZ[ˆš[K‚ˆˆX]™H[ÙXÜ™]È[\H
ÜˆHY˜][
BˆKˆÛXÚÈ‘\ŞH‹ˆHš\œİZ[ZÙ\ÈH™]ÈZ[]\Ë‚ˆ‹ˆÚ\™HH™\İ[[™ÈT“‚‚ˆÈÈİØÚÈY][Û‚‚•HØ[\Hš]™\ˆ[Ù[İ^\È\È]\ËˆHİØÚÈY][ÛˆÛÛ\[HXÚÙ\ˆ\È]HÜÙˆHYÙKX›İ™HHØ[\KYš]™\ˆ[œ]Ë[™H˜[›™\ˆÚİÜÈÚXÚ[ÙBš\ÈXİ]™NˆØ[\Hš]™\œÈÜˆ™X[İØÚÎˆPÒÑT‹ˆÙXİ[ÛˆLH™[İÈİ[ÛÈBœ™X[\İØÚÈ]Z[È
XİX[ÈœÈ\Üİ[\[ÛœËÛÛ[Y[\JK‚‚‹H
ŠÛÛ\[H]X˜\ÙNŠŠˆ]KØÛÛ\[šY\×İ\Ë˜Üİ˜ÛÈÛ™H›İÈ\ˆXÚÙ\ˆœ›ÛBHÉ”L
ÚZÚ\YXHÛÛœİ]Y[ÊKH\ÜÙ[Œ
TÚ\™\ÈUÓHZÛ[™ÜÊB˜[™TÑTH
˜\Ù\H˜Y\ˆ˜\Ù\[\İY
KˆXÚÙ\œÈ\ÙHXZÛÈ›Ü›BŠ”’Ë˜™XÛÛY\È”’ËP˜
KˆÛİ\˜ÙHT“ËİÛ›ØY]K›İÈÛİ[È[™H[œÚÚ\\İÚ]™X\ÛÛœÈ\™H[ˆØÜËØÛÛ\[WÙ—ÜÛİ\˜Ù\Ë›YÈšœÛÛ˜[™˜ØÜËØÛÛ\[WÙ—ÜÚÚ\Ë˜Üİ˜‚‹H
Š”ÙX\˜ÚŠŠˆ\HHXÚÙ\ˆÜˆÛÛ\[H˜[YH[™XÚÈœ›ÛHH\İ‚‹H
Š”™X[š[˜[˜ÚX[ÎŠŠˆXZÛÈš[˜[˜ÙHšXHYš[˜[˜ÙXİ\Y\È™]™[YKÛÜİÙ‚œ™]™[YKÜ\˜][™È^[œÙKÜ\˜][™È[˜ÛÛYK^[™™][˜ÛÛYKˆH]\İ˜ÛÛ\]Hš\ØØ[YX\ˆ\È\ÙYÈH\X[™]Ù\İÛÛ[[ˆ\ÈÚÚ\Y‚‹H
Š”Ø[YH”	HšY]ÜÎŠŠˆ˜\ÙH[ÛH›Ü™XØ\İ
™^Lˆ[ÛÊKÛÜœİĞ˜\ÙKĞ™\İÜ›˜YË[ÛHØ\›Ëœ™XZËY]™[ˆ[™]]Ë]Üš][ˆÛÛ[Y[\KZ[œ›ÛHBœ™\ÜY[X™\œË‚‹H
ŠXİX[ÈœÈ\Üİ[\[ÛœÎŠŠˆ]™\H[œ]\È\İY[ˆHX›HÚ]]È˜\Ú\ÂŠXİX[Üˆ\Üİ[\[ÛŠH[™İÈ]Ø\ÈÙ]ˆÜ›İİØÙ[˜\š[ÈÙ™œÙ]ËÜ^š[™›][Ûˆ[™›]ÙX\ÛÛ˜[]H\™H\Üİ[\[ÛœËˆİ]]\ÈH›Ú™Xİ[Û‹›İš[™\İY[YšXÙK‚‹H
ŠÛX\ˆY\ÜØYÙ\Ë›ÈÜ˜\ÚŠŠˆ˜[šÜË[œİ\™\œË‘RUË[™ËÛÛ\[šY\ÈÚ]››È™]™[YH[™ÛÛ\[šY\ÈZ\ÜÚ[™Èİ][Y[›İÜÈÙ]HZ[ˆY\ÜØYÙK‚‹H
Š[XÛÛ\[H›ÛÙŠŠˆÛÛËİ\İØ[ØÛÛ\[šY\ËœX[œÈ]™\HXÚÙ\‚›İYÚ]™\HšY]È[™Üš]\ÈØÜËÜ›ÛÙ‹ØÛÛ\[Wİ\İÜ™\İ[Ë˜Üİ˜ŠXÚÙ\‹\İ™\İ[™X\ÛÛ˜
H[™ØÜËÜ›ÛÙ‹ØÛÛ\[Wİ\İÜİ[[X\KšœÛÛ˜‚‚ˆÈÈ™\È^[İ]‚˜™œKœH\™HX]È[™^Ù[^ÜœİØÚËœHİØÚÈY][ÛˆÛÛ\[H]X˜\ÙKXZÛÈš[˜[˜ÙK™X[XÛÛ\[H[Ù[˜\œHİ™X[[]YÙHØY\‚—Ø\Ü\KœHİ™X[[]YÙK\H
[œ]Ë›Ü™XØ\İØÙ[˜\š[ÜËÜ›˜YÊB—Ø\Ü\‹œHİ™X[[]YÙK\ˆ
˜\šX[˜ÙK›^X›HYÙ][ÛHØ\›Ë^Ü
B—Ø\ÜİØÚËœHİ™X[[]YÙKİØÚÈY][ÛˆÙXİ[Û‚ZWİ[YKœHÔÔÈ[™İHÛÛİ\œÂZWØÚ\ËœHÚ\[™S[\œÂ™œKœH
ÈÙœWÜ\
‹œH[™Ú[™H
œKœHØYÈH\ÊB™]KÈÛÛ\[šY\×İ\Ë˜Üİ‚ÛÛËÈZ[ØÛÛ\[WÙ‹œH[™\İØ[ØÛÛ\[šY\ËœB\İËÈ]\İİZ]B™ØÜËÈ[ˆİ]]\İİ]]›ÛÙˆØÜ™Y[œÚİÈ[™›ÛÙˆÔÕœÂ‹œİ™X[[]È[YHÛÛ™šYÂœ™\]Z\™[Y[Ë˜‚ˆÈÈ™\İ[YH[]‚ˆZ[Hš]™\‹X˜\ÙY”	H›Ü™XØ\İ[™È[™ØÙ[˜\š[È[™Ú[™H[ˆ]Ûˆ[™”İ™X[[]ˆL‹[[Û	“›Üˆ™YHØÙ[˜\š[ÜËÜ›˜YÈÙ[œÚ]]š]K[ÛBØ\›Ë›^X›HYÙ]›Û[™È›Ü™XØ\İ^Ù\[Ûˆ›YÜË[ˆ^Ù[^Ü˜[™H™X[\İØÚÈY][Ûˆ\Ú[™ÈXZÛÈš[˜[˜ÙH]H›ÜˆÌTË[\İY˜ÛÛ\[šY\ËÚ]ÌH]]ÛX]Y\İÈ\È[ˆ[XÛÛ\[H›ÛÙˆ[‹ˆ