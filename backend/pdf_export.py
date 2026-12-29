"""Text/vector-only PDF writer. No image decoder or executable PDF content."""
import re
import textwrap


def literal(value):
    value = str(value).replace('\r', ' ').replace('\n', ' ')
    value = ''.join(c if ord(c) >= 32 else ' ' for c in value)
    return value.encode('cp1252', 'replace').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')


class Canvas:
    def __init__(self, buffer, pagesize=(595, 842)):
        self.buffer, self.size = buffer, pagesize
        self.title, self.font, self.font_size, self.color = '', 'F1', 10, '0 0 0'
        self.pages, self.commands = [], []

    def setTitle(self, title):
        self.title = title

    def setFont(self, name, size):
        self.font = 'F2' if name.endswith('Bold') else 'F1'
        self.font_size = float(size)

    def setFillColor(self, color):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise ValueError('Expected hex color')
        self.color = ' '.join(str(int(color[i:i+2], 16)/255) for i in (1, 3, 5))

    def drawString(self, x, y, text):
        head = f'BT /{self.font} {self.font_size:g} Tf {self.color} rg 1 0 0 1 {float(x):g} {float(y):g} Tm ('
        self.commands.append(head.encode('ascii') + literal(text) + b') Tj ET\n')

    def showPage(self):
        self.pages.append(b''.join(self.commands))
        self.commands = []

    def save(self):
        if self.commands or not self.pages:
            self.showPage()
        objects = [b'', b'', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
                   b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
                   b'<< /Title (' + literal(self.title) + b') >>']
        kids = []
        for content in self.pages:
            page_id = len(objects)+1
            kids.append(f'{page_id} 0 R')
            objects.append((f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.size[0]} {self.size[1]}] '
                            f'/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {page_id+1} 0 R >>').encode())
            objects.append(f'<< /Length {len(content)} >>\nstream\n'.encode()+content+b'endstream')
        objects[0] = b'<< /Type /Catalog /Pages 2 0 R >>'
        objects[1] = f'<< /Type /Pages /Count {len(kids)} /Kids [{" ".join(kids)}] >>'.encode()
        output = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'); offsets = [0]
        for i, obj in enumerate(objects, 1):
            offsets.append(len(output)); output.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
        start = len(output)
        output.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
        for offset in offsets[1:]:
            output.extend(f'{offset:010d} 00000 n \n'.encode())
        output.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
        self.buffer.write(output)


def document(title, paragraphs, headers, rows, notes):
    import io
    buffer = io.BytesIO(); canvas = Canvas(buffer); canvas.setTitle(title)
    y = 790
    def line(text, bold=False, size=10):
        nonlocal y
        if y < 55:
            canvas.showPage(); y = 790
        canvas.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
        canvas.drawString(38, y, text); y -= size+8
    line(title, True, 18)
    for paragraph in paragraphs:
        for part in textwrap.wrap(str(paragraph), 92): line(part)
    y -= 10
    for row in [headers, *rows]:
        for i, cell in enumerate(row):
            canvas.setFont('Helvetica-Bold' if row is headers else 'Helvetica', 9)
            canvas.drawString(38+i*76, y, cell)
        y -= 24
    y -= 10
    for note in notes:
        for part in textwrap.wrap(note, 92): line(part)
    canvas.save(); return buffer.getvalue()
