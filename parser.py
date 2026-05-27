import pdfplumber
import pandas as pd
import re
import io
from datetime import datetime

def parse_statement(file_content, filename):
    if filename.endswith('.pdf'):
        return parse_pdf(file_content)
    elif filename.endswith('.csv'):
        return parse_csv(file_content)
    elif filename.endswith(('.xls', '.xlsx')):
        return parse_excel(file_content)
    else:
        raise ValueError("Unsupported file format")

def parse_pdf(file_content):
    transactions = []
    # Try to find the year from the statement date
    year = datetime.now().year
    
    # Regex pattern: Date (MM/DD), Description, Amount (can include commas and minus sign)
    # This pattern matches Chase-style statement lines
    pattern = r'(\d{2}/\d{2})\s+(.*?)\s+(-?[\d,]+\.\d{2})'
    
    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
        # First pass to find statement year
        for page in pdf.pages:
            text = page.extract_text()
            if not text:
                continue
            
            # Look for Statement Date: MM/DD/YY
            date_match = re.search(r'Statement Date:\s+\d{2}/\d{2}/(\d{2,4})', text)
            if date_match:
                year_str = date_match.group(1)
                if len(year_str) == 2:
                    year = 2000 + int(year_str)
                else:
                    year = int(year_str)
                break

        # Second pass to extract transactions
        for page in pdf.pages:
            text = page.extract_text()
            if not text:
                continue
                
            for line in text.split('\n'):
                # Clean up the line (some lines have extra spaces or weird characters)
                line = line.strip()
                match = re.search(pattern, line)
                if match:
                    date_short, desc, amount_str = match.groups()
                    
                    # Skip summary lines that might match the pattern
                    if any(x in desc.upper() for x in ["TOTALS YEAR-TO-DATE", "TRANSACTIONS THIS CYCLE", "CREDIT LIMIT"]):
                        continue

                    try:
                        # Handle commas in amount
                        amount = float(amount_str.replace(',', ''))
                        
                        # Combine short date with year
                        month, day = map(int, date_short.split('/'))
                        
                        # Handle year wrap-around if necessary (simple version)
                        # If statement is in Jan/Feb and transaction is in Nov/Dec, it's likely previous year
                        # But for now, we'll just use the statement year.
                        date_obj = datetime(year, month, day)
                        date_str = date_obj.strftime("%Y-%m-%d")
                        
                        transactions.append({
                            "date": date_str,
                            "description": desc.strip(),
                            "amount": amount
                        })
                    except Exception as e:
                        print(f"Error parsing line '{line}': {e}")
                        continue
    return transactions

def parse_csv(file_content):
    df = pd.read_csv(io.BytesIO(file_content))
    return process_dataframe(df)

def parse_excel(file_content):
    df = pd.read_excel(io.BytesIO(file_content))
    return process_dataframe(df)

def process_dataframe(df):
    transactions = []
    # Normalize column names
    df.columns = [str(c).lower().strip() for c in df.columns]
    
    # Try to find relevant columns
    date_col = next((c for c in df.columns if 'date' in c), None)
    desc_col = next((c for c in df.columns if any(x in c for x in ['desc', 'particular', 'narrative'])), None)
    amount_col = next((c for c in df.columns if any(x in c for x in ['amount', 'debit', 'value'])), None)
    
    if not (date_col and desc_col and amount_col):
        # Fallback to column index if names don't match
        date_col, desc_col, amount_col = df.columns[0], df.columns[1], df.columns[2]

    for _, row in df.iterrows():
        try:
            date_val = str(row[date_col])
            # Attempt date parsing
            date_obj = pd.to_datetime(date_val)
            date_str = date_obj.strftime("%Y-%m-%d")
            
            transactions.append({
                "date": date_str,
                "description": str(row[desc_col]).strip(),
                "amount": abs(float(row[amount_col]))
            })
        except:
            continue
            
    return transactions
