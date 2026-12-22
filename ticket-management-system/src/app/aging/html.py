from app.aging import util


def render_html(rep):
    rows = "".join("<tr><td>%s</td><td>%d</td><td>%s</td></tr>" % (l, c, util.money(t))
                   for l, c, t in zip(rep["labels"], rep["counts"], rep["totals"]))
    return "<table>" + rows + "</table>"
