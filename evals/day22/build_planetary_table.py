"""Build a readable, table-first PDF from the cited NSSDCA metric fact sheet values."""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


OUT = Path(__file__).parent / "corpus" / "planetary-fact-sheet-study-table.pdf"

PLANETS = [
    "Mercury", "Venus", "Earth", "Moon", "Mars",
    "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto",
]

# Values transcribed from NASA NSSDCA's metric fact sheet, accessed 2026-12-15.
# The Moon's distance and orbital values are Earth-relative as explained in the source notes.
METRICS = [
    ("Mass", "10^24 kg", ["0.330", "4.87", "5.97", "0.073", "0.642", "1898", "568", "86.8", "102", "0.0130"]),
    ("Diameter", "km", ["4879", "12,104", "12,756", "3475", "6792", "142,984", "120,536", "51,118", "49,528", "2376"]),
    ("Density", "kg/m^3", ["5429", "5243", "5514", "3340", "3934", "1326", "687", "1270", "1638", "1850"]),
    ("Gravity", "m/s^2", ["3.7", "8.9", "9.8", "1.6", "3.7", "23.1", "9.0", "8.7", "11.0", "0.6"]),
    ("Escape velocity", "km/s", ["4.3", "10.4", "11.2", "2.4", "5.0", "59.5", "35.5", "21.3", "23.5", "1.2"]),
    ("Rotation period", "hours", ["1407.6", "-5832.5", "23.9", "655.7", "24.6", "9.9", "10.7", "-17.2", "16.1", "-153.3"]),
    ("Length of day", "hours", ["4222.6", "2802.0", "24.0", "708.7", "24.7", "9.9", "10.7", "17.2", "16.1", "153.3"]),
    ("Distance from Sun", "10^6 km", ["57.9", "108.2", "149.6", "0.384*", "228.0", "778.5", "1432.0", "2867.0", "4515.0", "5906.4"]),
    ("Perihelion", "10^6 km", ["46.0", "107.5", "147.1", "0.363*", "206.7", "740.6", "1357.6", "2732.7", "4471.1", "4436.8"]),
    ("Aphelion", "10^6 km", ["69.8", "108.9", "152.1", "0.406*", "249.3", "816.4", "1506.5", "3001.4", "4558.9", "7375.9"]),
    ("Orbital period", "days", ["88.0", "224.7", "365.2", "27.3*", "687.0", "4331", "10,747", "30,589", "59,800", "90,560"]),
    ("Orbital velocity", "km/s", ["47.4", "35.0", "29.8", "1.0*", "24.1", "13.1", "9.7", "6.8", "5.4", "4.7"]),
    ("Orbital inclination", "degrees", ["7.0", "3.4", "0.0", "5.1", "1.8", "1.3", "2.5", "0.8", "1.8", "17.2"]),
    ("Orbital eccentricity", "unitless", ["0.206", "0.007", "0.017", "0.055", "0.094", "0.049", "0.052", "0.047", "0.010", "0.244"]),
    ("Obliquity to orbit", "degrees", ["0.034", "177.4", "23.4", "6.7", "25.2", "3.1", "26.7", "97.8", "28.3", "119.5"]),
    ("Mean temperature", "Celsius", ["167", "464", "15", "-20", "-65", "-110", "-140", "-195", "-200", "-225"]),
    ("Surface pressure", "bars", ["0", "92", "1", "0", "0.01", "Unknown*", "Unknown*", "Unknown*", "Unknown*", "0.00001"]),
    ("Number of moons", "count", ["0", "0", "1", "0", "2", "95", "274", "28", "16", "5"]),
    ("Ring system", "yes/no", ["No", "No", "No", "No", "No", "Yes", "Yes", "Yes", "Yes", "No"]),
    ("Global magnetic field", "yes/no", ["Yes", "No", "Yes", "No", "No", "Yes", "Yes", "Yes", "Yes", "Unknown"]),
]


def make_table(planets: list[str]) -> Table:
    indexes = [PLANETS.index(planet) for planet in planets]
    data = [["Property", "Unit", *planets]]
    data.extend([[name, unit, *(values[i] for i in indexes)] for name, unit, values in METRICS])
    table = Table(data, colWidths=[39 * mm, 25 * mm, *([27 * mm] * len(planets))], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16324F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("ALIGN", (2, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#78909C")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF1F5")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def build() -> None:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Subhead", parent=styles["BodyText"], fontSize=9, leading=12))
    styles.add(ParagraphStyle(name="SourceNote", parent=styles["BodyText"], fontSize=7.5, leading=10))
    story = []
    pages = [PLANETS[:5], PLANETS[5:]]
    for page_number, planets in enumerate(pages):
        if page_number:
            story.append(PageBreak())
        story.append(Paragraph("Planetary Fact Sheet - Metric Data", styles["Title"]))
        story.append(Paragraph(
            "Study table transcription for retrieval and table-question evaluation. "
            "This project-created learning artifact is not an official NASA publication.",
            styles["Subhead"],
        ))
        story.append(Spacer(1, 5 * mm))
        story.append(make_table(planets))
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(
            "Moon notes: its distance, perihelion, and aphelion values are Earth-relative; its "
            "orbital period is sidereal and its orbital velocity is around Earth. Negative rotation "
            "periods indicate retrograde rotation. Unknown pressure is not zero. Mean temperature "
            "is a whole-body average or, for gas giants, the 1-bar level.",
            styles["SourceNote"],
        ))
        story.append(Paragraph(
            "Source values: NASA/NSSDCA, Planetary Fact Sheet - Metric, last updated "
            "13 Nov 2026, https://nssdc.gsfc.nasa.gov/planetary/factsheet/index.html. "
            "Definitions and caveats: https://nssdc.gsfc.nasa.gov/planetary/factsheet/planetfact_notes.html. "
            "No NASA affiliation or endorsement is implied.",
            styles["SourceNote"],
        ))
    document = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm,
        title="Planetary Fact Sheet - Metric Study Table",
        author="AI Engineering Learning Project",
    )
    document.build(story)
    print(OUT)


if __name__ == "__main__":
    build()
