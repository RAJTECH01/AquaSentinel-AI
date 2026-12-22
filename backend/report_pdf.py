"""Isolated text-only PDF extraction. Parent enforces timeout and file size."""
import io
import sys


def main():
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(2 * 1024 * 1024 + 1)))
    if reader.is_encrypted or len(reader.pages) > 10:
        raise ValueError("Encrypted or over ten pages")
    parts = []
    for page in reader.pages:
        content = page.get_contents()
        if content and len(content.get_data()) > 2 * 1024 * 1024:
            raise ValueError("Page content too large")
        parts.append(page.extract_text() or "")
        if sum(map(len, parts)) > 80000:
            raise ValueError("Text too large")
    sys.stdout.buffer.write("\n".join(parts).encode("utf-8"))


if __name__ == "__main__":
    main()
