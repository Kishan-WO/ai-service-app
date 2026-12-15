from pathlib import Path

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


folder = Path(__file__).parent
output = folder / "day-22-handoff.pdf"
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="BodyCompact", parent=styles["BodyText"], leading=14, spaceAfter=6))
styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], spaceBefore=10, spaceAfter=5))
styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=10))

story = []
for raw in (folder / "HANDOFF.md").read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line:
        story.append(Spacer(1, 3))
    elif line.startswith("# "):
        story.append(Paragraph(line[2:], styles["Title"]))
    elif line.startswith("## "):
        story.append(Paragraph(line[3:], styles["Section"]))
    elif line.startswith("- "):
        story.append(Paragraph("- " + line[2:], styles["BodyCompact"]))
    elif line[:1].isdigit() and ". " in line[:4]:
        story.append(Paragraph(line, styles["BodyCompact"]))
    else:
        escaped = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        escaped = escaped.replace("`", "")
        story.append(Paragraph(escaped, styles["BodyCompact"]))

doc = SimpleDocTemplate(
    str(output), pagesize=letter, rightMargin=0.7 * inch, leftMargin=0.7 * inch,
    topMargin=0.65 * inch, bottomMargin=0.65 * inch,
    title="Day 22 Handoff", author="AI Engineering Learning Project",
)
doc.build(story)
print(output)
