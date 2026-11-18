import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def criar_pdf(caminho: Path, paginas: list[str]) -> None:
    """Gera um PDF simples com texto (uma linha por linha do texto), sem dependências."""
    objs: list[bytes] = []
    n = len(paginas)
    # 1 catálogo, 2 páginas, 3 fonte, depois (página, conteúdo) para cada página
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for i, texto in enumerate(paginas):
        linhas = []
        for j, ln in enumerate(texto.split("\n")):
            esc = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            linhas.append(f"BT /F1 11 Tf 50 {780 - 16 * j} Td ({esc}) Tj ET")
        stream = "\n".join(linhas).encode("cp1252")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>".encode())
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for k, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{k} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    caminho.write_bytes(bytes(out))
