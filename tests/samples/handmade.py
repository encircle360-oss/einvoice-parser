"""PDFs written byte by byte, for what a PDF library would not write: embedded files that inflate far beyond
their size, a declared size, chains of filters, and name trees that loop or nest deep."""

import zlib

CII = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
GOOD = f'<CrossIndustryInvoice xmlns="{CII}"><ExchangedDocument><ID>R-1</ID></ExchangedDocument></CrossIndustryInvoice>'
"""The smallest invented e-invoice: a CII document with a number."""


def invoice(number: str = "R-1", extra: str = "") -> bytes:
	return (
		GOOD.replace("R-1", number)
		.replace("</CrossIndustryInvoice>", extra + "</CrossIndustryInvoice>")
		.encode()
	)


def build(objects: dict[int, bytes]) -> bytes:
	"""A PDF of the given objects, object 1 its catalog, with a cross-reference table."""
	out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
	offsets: dict[int, int] = {}
	for number in sorted(objects):
		offsets[number] = len(out)
		out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
	start = len(out)
	size = max(objects) + 1
	out += f"xref\n0 {size}\n".encode() + b"0000000000 65535 f \n"
	for number in range(1, size):
		out += (
			f"{offsets[number]:010d} 00000 n \n" if number in offsets else "0000000000 65535 f \n"
		).encode()
	out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
	return bytes(out)


def stream(data: bytes, *, deflate: int = 0, size: int | None = None) -> bytes:
	"""An embedded file stream, deflated ``deflate`` times, with a declared ``size`` in its parameters."""
	body = data
	for _ in range(deflate):
		body = zlib.compress(body, 9)
	filters = b"/Filter [" + b"/FlateDecode " * deflate + b"] " if deflate else b""
	params = f"/Params << /Size {size} >> ".encode() if size is not None else b""
	return (
		b"<< /Type /EmbeddedFile "
		+ filters
		+ params
		+ f"/Length {len(body)} >>\nstream\n".encode()
		+ body
		+ b"\nendstream"
	)


def bomb(megabytes: int) -> bytes:
	"""A stream of a few KiB that inflates to so many megabytes of blanks."""
	return stream(b" " * (megabytes * 1000 * 1000), deflate=1)


def objects(files: list[tuple[str, bytes]]) -> dict[int, bytes]:
	"""The objects of a PDF with the files embedded in a flat name tree: 1 catalog, 2 pages, 3 names, then each
	file's stream and file specification from object 10 on."""
	found = {1: b"<< /Type /Catalog /Pages 2 0 R /Names 3 0 R >>", 2: b"<< /Type /Pages /Kids [] /Count 0 >>"}
	entries = []
	number = 10
	for name, data in files:
		found[number] = data
		found[number + 1] = (
			f"<< /Type /Filespec /F ({name}) /UF ({name}) /EF << /F {number} 0 R >> >>".encode()
		)
		entries.append(f"({name}) {number + 1} 0 R")
		number += 2
	found[3] = ("<< /EmbeddedFiles << /Names [" + " ".join(entries) + "] >> >>").encode()
	return found


def pdf(files: list[tuple[str, bytes]]) -> bytes:
	return build(objects(files))
