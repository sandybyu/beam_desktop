from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Flowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


INK = colors.HexColor("#172b3b")
MUTED = colors.HexColor("#617282")
BLUE = colors.HexColor("#1768ac")
BLUE_FILL = colors.HexColor("#dcecf8")
GRID = colors.HexColor("#dfe6ec")
GREEN = colors.HexColor("#23845c")
RED = colors.HexColor("#bd4d4d")


def _number(value, digits=2):
    return f"{value:.{digits}f}"


def _diagram_y(value, max_abs, baseline, amplitude, kind):
    direction = -1 if kind == "deflection" else 1
    return baseline + direction * value / max_abs * amplitude


class AnalysisFigures(Flowable):
    def __init__(self, state, result):
        Flowable.__init__(self)
        self.state = state
        self.result = result
        self.height = 402

    def wrap(self, available_width, available_height):
        self.width = available_width
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        width = self.width
        top = self.height
        result = self.result
        left = 44
        right = width - 18
        span = result["L"]
        x_position = lambda x: left + (right - left) * x / span

        canvas.saveState()
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(0, top - 10, "Beam and analysis diagrams")

        beam_y = top - 48
        if self.state["support"] == "simple":
            for x in (left, right):
                path = canvas.beginPath()
                path.moveTo(x, beam_y - 2)
                path.lineTo(x - 8, beam_y - 15)
                path.lineTo(x + 8, beam_y - 15)
                path.close()
                canvas.setFillColor(colors.HexColor("#dce5ec"))
                canvas.setStrokeColor(MUTED)
                canvas.drawPath(path, stroke=1, fill=1)
        else:
            wall_x = left - 12
            canvas.setStrokeColor(MUTED)
            canvas.setLineWidth(4)
            canvas.line(wall_x, beam_y - 17, wall_x, beam_y + 3)
            canvas.setLineWidth(0.7)
            for y in range(int(beam_y - 16), int(beam_y + 2), 5):
                canvas.line(wall_x - 5, y, wall_x, y + 4)

        canvas.setStrokeColor(INK)
        canvas.setLineWidth(3)
        canvas.line(left, beam_y, right, beam_y)

        def draw_down_arrow(x, label):
            canvas.setStrokeColor(BLUE)
            canvas.setFillColor(BLUE)
            start_y = beam_y + 27
            end_y = beam_y + 4
            canvas.setLineWidth(0.8)
            canvas.line(x, start_y, x, end_y + 3)
            arrow = canvas.beginPath()
            arrow.moveTo(x, end_y)
            arrow.lineTo(x - 2.5, end_y + 4)
            arrow.lineTo(x + 2.5, end_y + 4)
            arrow.close()
            canvas.drawPath(arrow, stroke=0, fill=1)
            if label:
                canvas.setFont("Helvetica", 6.5)
                canvas.drawCentredString(x, start_y + 3, label)

        for load in result["uniforms"]:
            start_x = x_position(load["start"])
            end_x = x_position(load["end"])
            canvas.setStrokeColor(BLUE)
            canvas.setLineWidth(0.8)
            canvas.line(start_x, beam_y + 27, end_x, beam_y + 27)
            count = max(2, min(18, int((end_x - start_x) / 24)))
            for index in range(count + 1):
                x = start_x + (end_x - start_x) * index / count
                draw_down_arrow(x, "")
            canvas.setFillColor(BLUE)
            canvas.setFont("Helvetica", 7)
            canvas.drawCentredString(
                (start_x + end_x) / 2,
                beam_y + 33,
                f"{_number(load['magnitude'])} kip/ft",
            )

        for load in result["points"]:
            x = x_position(load["x"])
            draw_down_arrow(x, f"{_number(load['magnitude'])} k")
            canvas.setFillColor(colors.white)
            canvas.setStrokeColor(BLUE)
            canvas.circle(x, beam_y, 3.5, stroke=1, fill=1)

        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7)
        if self.state["support"] == "simple":
            canvas.drawString(left - 8, beam_y - 27, f"R1 {_number(result['reaction_left'])} k")
            canvas.drawRightString(right + 8, beam_y - 27, f"R2 {_number(result['reaction_right'])} k")
        else:
            canvas.drawString(
                left - 8,
                beam_y - 27,
                f"R {_number(result['reaction_left'])} k, "
                f"M {_number(result['fixed_moment'])} kip-ft",
            )
        canvas.drawCentredString((left + right) / 2, beam_y - 27, f"Span {_number(span)} ft")

        diagrams = [
            ("Shear", "kips", result["shear_plot"], "shear"),
            ("Moment", "kip-ft", result["moment_plot"], "moment"),
            ("Deflection", "in", result["deflection_plot"], "deflection"),
        ]
        row_top = top - 105
        for index, (title, units, series, kind) in enumerate(diagrams):
            chart_top = row_top - index * 96
            baseline = chart_top - 48
            plot_left = left
            plot_right = right
            amplitude = 24
            values = [point["value"] for point in series]
            max_abs = max((abs(value) for value in values), default=0.0) or 1.0

            if kind == "shear":
                extrema = [
                    (result["max_shear"], f"Max {_number(result['max_shear']['value'])} k"),
                    (result["min_shear"], f"Min {_number(result['min_shear']['value'])} k"),
                ]
            elif kind == "moment":
                peak = result["max_moment"]
                extrema = [(peak, f"Max {_number(peak['value'])} kip-ft")]
            else:
                peak = result["max_deflection"]
                extrema = [(peak, f"Max {_number(abs(peak['value']), 3)} in")]

            canvas.setFillColor(INK)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawString(0, chart_top - 10, f"{title} diagram ({units})")

            canvas.setStrokeColor(GRID)
            canvas.setLineWidth(0.5)
            canvas.line(plot_left, baseline - amplitude, plot_right, baseline - amplitude)
            canvas.line(plot_left, baseline + amplitude, plot_right, baseline + amplitude)

            if series:
                path = canvas.beginPath()
                fill_path = canvas.beginPath()
                first_x = plot_left + (plot_right - plot_left) * series[0]["x"] / span
                fill_path.moveTo(first_x, baseline)
                for point_index, point in enumerate(series):
                    x = plot_left + (plot_right - plot_left) * point["x"] / span
                    y = _diagram_y(point["value"], max_abs, baseline, amplitude, kind)
                    if point_index == 0:
                        path.moveTo(x, y)
                    else:
                        path.lineTo(x, y)
                    fill_path.lineTo(x, y)
                last_x = plot_left + (plot_right - plot_left) * series[-1]["x"] / span
                fill_path.lineTo(last_x, baseline)
                fill_path.close()
                canvas.setFillColor(BLUE_FILL)
                canvas.drawPath(fill_path, stroke=0, fill=1)
                canvas.setStrokeColor(colors.HexColor("#9aa9b6"))
                canvas.setLineWidth(0.85)
                canvas.line(plot_left, baseline, plot_right, baseline)
                canvas.setStrokeColor(BLUE)
                canvas.setLineWidth(1.25)
                canvas.drawPath(path, stroke=1, fill=0)

                for point, label in extrema:
                    x = plot_left + (plot_right - plot_left) * point["x"] / span
                    y = _diagram_y(point["value"], max_abs, baseline, amplitude, kind)
                    self._draw_extremum_label(canvas, x, y, label, plot_left, plot_right)

            canvas.setFillColor(MUTED)
            canvas.setFont("Helvetica", 6.5)
            canvas.drawString(plot_left, baseline - amplitude - 10, "0 ft")
            canvas.drawCentredString((plot_left + plot_right) / 2, baseline - amplitude - 10,
                                     f"{_number(span / 2)} ft")
            canvas.drawRightString(plot_right, baseline - amplitude - 10, f"{_number(span)} ft")

        canvas.restoreState()

    @staticmethod
    def _draw_extremum_label(canvas, x, y, label, plot_left, plot_right):
        font_size = 6.5
        text_width = canvas.stringWidth(label, "Helvetica-Bold", font_size)
        if x <= plot_left + text_width / 2 + 5:
            anchor_x = x + 5
            draw_label = canvas.drawString
            background_left = anchor_x - 2
        elif x >= plot_right - text_width / 2 - 5:
            anchor_x = x - 5
            draw_label = canvas.drawRightString
            background_left = anchor_x - text_width - 2
        else:
            anchor_x = x
            draw_label = canvas.drawCentredString
            background_left = anchor_x - text_width / 2 - 2

        baseline = y + 3
        canvas.setFillColor(colors.white)
        canvas.rect(background_left, baseline - 1, text_width + 4, 9, stroke=0, fill=1)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", font_size)
        draw_label(anchor_x, baseline, label)


def _page_footer(canvas, document):
    canvas.saveState()
    canvas.setStrokeColor(GRID)
    canvas.line(36, 29, letter[0] - 36, 29)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(36, 18, "Simplified educational screening; not a full AISC 360 or NDS design.")
    canvas.drawRightString(letter[0] - 36, 18, f"Page {document.page}")
    canvas.restoreState()


def write_calculation_sheet(path, state, result):
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CalculationSheetTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=INK,
        alignment=TA_LEFT,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "CalculationSheetSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=MUTED,
        spaceAfter=8,
    )
    cell_style = ParagraphStyle(
        "CalculationSheetCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=INK,
    )
    label_style = ParagraphStyle(
        "CalculationSheetLabel",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=MUTED,
    )

    document = SimpleDocTemplate(
        path,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=38,
        title="Beam Designer Calculation Sheet",
        author="Beam Designer",
    )
    section = state["section"]
    material_name = escape(state["material"])
    section_name = escape(section["name"])
    section_details = (
        f"Ix {_number(section['I'])} in^4; Sx {_number(section['S'])} in^3; "
        f"E {_number(state['E'])} ksi; Fb {_number(state['Fb'])} ksi"
    )
    if section.get("weight") is not None:
        section_details += f"; weight {_number(section['weight'])} lb/ft"
    input_rows = [
        [
            Paragraph("Support", label_style),
            Paragraph(escape(state["support_label"]), cell_style),
            Paragraph("Span", label_style),
            Paragraph(f"{_number(state['span'])} ft", cell_style),
        ],
        [
            Paragraph("Material", label_style),
            Paragraph(material_name, cell_style),
            Paragraph("Section", label_style),
            Paragraph(section_name, cell_style),
        ],
        [
            Paragraph("Properties", label_style),
            Paragraph(section_details, cell_style),
            Paragraph("Deflection limit", label_style),
            Paragraph(f"L/{state['deflection_limit']}", cell_style),
        ],
    ]
    input_table = Table(input_rows, colWidths=(62, 187, 83, 188))
    input_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f8fa")),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    load_rows = [[
        Paragraph("Load", label_style),
        Paragraph("Magnitude", label_style),
        Paragraph("Position / Start", label_style),
        Paragraph("End", label_style),
    ]]
    for index, load in enumerate(state["loads"], start=1):
        if load["type"] == "point":
            kind = f"Point load {index}"
            magnitude = f"{_number(load['magnitude'])} kips"
            position = f"{_number(load['position'])} ft"
            end = "-"
        else:
            kind = f"Uniform load {index}"
            magnitude = f"{_number(load['magnitude'])} kips/ft"
            position = f"{_number(load['start'])} ft"
            end = f"{_number(load['end'])} ft"
        load_rows.append([
            Paragraph(escape(kind), cell_style),
            Paragraph(escape(magnitude), cell_style),
            Paragraph(escape(position), cell_style),
            Paragraph(escape(end), cell_style),
        ])
    loads_table = Table(load_rows, colWidths=(150, 128, 132, 110), repeatRows=1)
    loads_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9f3fb")),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    bending_stress = abs(result["max_moment"]["value"]) * 12.0 / section["S"]
    allowable_deflection = state["span"] * 12.0 / state["deflection_limit"]
    maximum_deflection = abs(result["max_deflection"]["value"])
    checks = [
        ("Bending", f"{_number(bending_stress, 3)} ksi / {_number(state['Fb'], 3)} ksi",
         bending_stress <= state["Fb"]),
        ("Deflection", f"{_number(maximum_deflection, 3)} in / {_number(allowable_deflection, 3)} in",
         maximum_deflection <= allowable_deflection),
    ]
    check_rows = [[
        Paragraph("Check", label_style),
        Paragraph("Actual / Allowable", label_style),
        Paragraph("Result", label_style),
    ]]
    for name, value, passed in checks:
        check_rows.append([
            Paragraph(name, cell_style),
            Paragraph(value, cell_style),
            Paragraph("PASS" if passed else "FAIL", cell_style),
        ])
    check_table = Table(check_rows, colWidths=(150, 260, 110))
    check_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
        ("BACKGROUND", (2, 1), (2, 1), colors.HexColor("#eaf6ef") if checks[0][2] else colors.HexColor("#fff0ef")),
        ("BACKGROUND", (2, 2), (2, 2), colors.HexColor("#eaf6ef") if checks[1][2] else colors.HexColor("#fff0ef")),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for row_index, check in enumerate(checks, start=1):
        check_style.append(("TEXTCOLOR", (2, row_index), (2, row_index), GREEN if check[2] else RED))
    check_table.setStyle(TableStyle(check_style))

    story = [
        Paragraph("Beam Designer - Calculation Sheet", title_style),
        Paragraph("Inputs, beam loading, analysis diagrams, and screening checks", subtitle_style),
        input_table,
        Spacer(1, 7),
        Paragraph("Applied loads", label_style),
        Spacer(1, 3),
        loads_table,
        Spacer(1, 8),
        AnalysisFigures(state, result),
        Spacer(1, 5),
        Paragraph("Design checks", label_style),
        Spacer(1, 3),
        check_table,
    ]
    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
