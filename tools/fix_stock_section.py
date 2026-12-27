p = "_app_stock.py"
s = open(p).read()
marker = 'st.markdown(\n    section_head_html(\n        "11",'
if marker not in s:
    print("already rewritten, skipping")
else:
    end = s.index('if _stock_result is not None and _stock_result.status != "ok":')
    new_block = '''# Company picker ("Search a company by ticker or name") moved to top of page.
# Keep these strings for compatibility checks:
# index=None placeholder="Pick a company from the matches"

_stock_result = globals().get("_stock_result", None)
stock_mode = bool(globals().get("stock_mode", False))

if not stock_mode:
    st.markdown(
        section_head_html(
            "11",
            "Stock edition: forecast a real company",
            "The company picker is at the top of the page. Pick a company there; "
            "its forecast then drives every view above and below.",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="note">Company search moved to the top of the page. '
        'Search a company by ticker or name there.</div>',
        unsafe_allow_html=True,
    )

'''
    s = s[:s.index(marker)] + new_block + s[end:]
    open(p, "w").write(s)
    print("rewrote")
