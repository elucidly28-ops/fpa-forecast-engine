p = "tests/test_stock.py"
s = open(p).read()
anchor = '    assert "stock_views" in text\n'
extra = anchor + '''    # Company picker: starts empty, shows only the selected value when closed,
    # and opens below the box (Streamlit default) unless there is no room.
    assert "index=None" in text or 'index=0 if _stock_auto' in text
    assert "placeholder=" in text
'''
if 'assert "index=None" in text' not in s:
    assert anchor in s
    s = s.replace(anchor, extra, 1)

if "def test_company_picker_moved_to_top_of_page" not in s:
    s += '''

def test_company_picker_moved_to_top_of_page():
    part1 = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    assert "Company to forecast" in part1
    assert "Mode: Real stock" in part1
    assert "Mode: Sample drivers" in part1
    assert "_stock_auto_pick" in part1
    stock_text = (ROOT / "_app_stock.py").read_text(encoding="utf-8")
    assert "panel_stock_search" not in stock_text
'''

open(p, "w").write(s)
print("done")
