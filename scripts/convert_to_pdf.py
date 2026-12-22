from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted
from reportlab.lib.enums import TA_LEFT
import re
import os

def remove_special_chars(text):
    """Remove emojis and special characters from text"""
    # Remove emojis
    emoji_pattern = re.compile("["
        u"\U0001F600-\U0001F64F"
        u"\U0001F300-\U0001F5FF"
        u"\U0001F680-\U0001F6FF"
        u"\U0001F1E0-\U0001F1FF"
        u"\U00002702-\U000027B0"
        u"\U000024C2-\U0001F251"
        u"\U0001f926-\U0001f937"
        u"\U00010000-\U0010ffff"
        "]+", flags=re.UNICODE)
    text = emoji_pattern.sub('', text)
    
    # Replace common special characters
    replacements = {
        '→': '->', '←': '<-', '•': '-', '…': '...',
        '"': '"', '"': '"', ''': "'", ''': "'",
        '–': '-', '—': '-', '©': '(c)', '®': '(R)',
        'ã': 'a', 'á': 'a', 'à': 'a', 'â': 'a',
        'é': 'e', 'ê': 'e', 'í': 'i', 'ó': 'o',
        'õ': 'o', 'ô': 'o', 'ú': 'u', 'ç': 'c',
        'Ã': 'A', 'Á': 'A', 'À': 'A', 'Â': 'A',
        'É': 'E', 'Ê': 'E', 'Í': 'I', 'Ó': 'O',
        'Õ': 'O', 'Ô': 'O', 'Ú': 'U', 'Ç': 'C',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    # Replace XML special characters
    text = text.replace('&', '&amp;')
    text = text.replace('<', '&lt;')
    text = text.replace('>', '&gt;')
    
    return text

def convert_md_to_pdf(md_path, pdf_path):
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                           leftMargin=2*cm, rightMargin=2*cm,
                           topMargin=2*cm, bottomMargin=2*cm)
    
    styles = getSampleStyleSheet()
    
    # Custom styles
    styles.add(ParagraphStyle(name='H1', fontSize=18, spaceAfter=12, fontName='Helvetica-Bold'))
    styles.add(ParagraphStyle(name='H2', fontSize=15, spaceAfter=10, fontName='Helvetica-Bold'))
    styles.add(ParagraphStyle(name='H3', fontSize=13, spaceAfter=8, fontName='Helvetica-Bold'))
    styles.add(ParagraphStyle(name='H4', fontSize=11, spaceAfter=6, fontName='Helvetica-Bold'))
    styles.add(ParagraphStyle(name='MyBody', fontSize=10, spaceAfter=6))
    styles.add(ParagraphStyle(name='MyBullet', fontSize=10, spaceAfter=4, leftIndent=20))
    styles.add(ParagraphStyle(name='MyCode', fontSize=8, fontName='Courier', spaceAfter=6,
                              leftIndent=10, backColor='#f0f0f0'))
    
    story = []
    lines = content.split('\n')
    in_code_block = False
    code_block = []
    
    for line in lines:
        # Code blocks
        if line.strip().startswith('```'):
            if in_code_block:
                code_text = '\n'.join(code_block)
                code_text = remove_special_chars(code_text)
                story.append(Preformatted(code_text, styles['MyCode']))
                story.append(Spacer(1, 6))
                code_block = []
            in_code_block = not in_code_block
            continue
            
        if in_code_block:
            code_block.append(line)
            continue
        
        clean_line = remove_special_chars(line)
        
        # Headers
        if line.startswith('#### '):
            story.append(Paragraph(clean_line[5:], styles['H4']))
        elif line.startswith('### '):
            story.append(Paragraph(clean_line[4:], styles['H3']))
        elif line.startswith('## '):
            story.append(Paragraph(clean_line[3:], styles['H2']))
        elif line.startswith('# '):
            story.append(Paragraph(clean_line[2:], styles['H1']))
        # Bullets
        elif line.strip().startswith('- ') or line.strip().startswith('* '):
            bullet_text = clean_line.strip()[2:]
            story.append(Paragraph(f"- {bullet_text}", styles['MyBullet']))
        elif re.match(r'^\d+\.', line.strip()):
            bullet_text = re.sub(r'^\d+\.\s*', '', clean_line.strip())
            story.append(Paragraph(f"- {bullet_text}", styles['MyBullet']))
        # Empty line
        elif not line.strip():
            story.append(Spacer(1, 6))
        # Regular paragraph
        elif clean_line.strip():
            story.append(Paragraph(clean_line, styles['MyBody']))
    
    doc.build(story)
    print(f'Created: {pdf_path}')

if __name__ == '__main__':
    docs_dir = os.path.dirname(os.path.abspath(__file__))
    
    files = [
        'DOCUMENTACAO_AGENTE_NOTICIAS_MOVER',
        'DOCUMENTACAO_AVALIADOR_REVISOR_FUNDEP'
    ]
    
    for filename in files:
        md_path = os.path.join(docs_dir, f'{filename}.md')
        pdf_path = os.path.join(docs_dir, f'{filename}.pdf')
        convert_md_to_pdf(md_path, pdf_path)
    
    print('\nAll files converted successfully!')

if __name__ == '__main__':
    docs_dir = os.path.dirname(os.path.abspath(__file__))
    
    files = [
        'DOCUMENTACAO_AGENTE_NOTICIAS_MOVER',
        'DOCUMENTACAO_AVALIADOR_REVISOR_FUNDEP'
    ]
    
    for filename in files:
        md_path = os.path.join(docs_dir, f'{filename}.md')
        pdf_path = os.path.join(docs_dir, f'{filename}.pdf')
        convert_md_to_pdf(md_path, pdf_path)
    
    print('\nAll files converted successfully!')
