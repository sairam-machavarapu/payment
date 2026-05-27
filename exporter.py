import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
import io

def export_to_excel(transactions):
    df = pd.DataFrame(transactions)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Transactions')
    return output.getvalue()

def export_to_pdf(transactions, summary):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    elements.append(Paragraph("Statement Analysis Report", styles['Title']))
    elements.append(Spacer(1, 12))

    # Summary
    elements.append(Paragraph(f"Summary", styles['Heading2']))
    elements.append(Paragraph(f"Total Spent: ${summary['total_spent']:.2f}", styles['Normal']))
    elements.append(Paragraph(f"Total Transactions: {summary['total_transactions']}", styles['Normal']))
    elements.append(Paragraph(f"Top Category: {summary['top_category']}", styles['Normal']))
    elements.append(Spacer(1, 20))

    # Transactions Table
    data = [["Date", "Description", "Category", "Amount"]]
    for t in transactions[:50]:  # Limit to top 50 for report brevity
        data.append([t['date'], t['description'][:30], t['category'], f"${t['amount']:.2f}"])

    t_table = Table(data)
    t_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(t_table)

    doc.build(elements)
    return buffer.getvalue()
