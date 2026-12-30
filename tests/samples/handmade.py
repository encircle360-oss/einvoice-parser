"""PDFs written byte by byte, for what a PDF library would not write: embedded files that inflate far beyond
their size, a declared size, chains of filters, and name trees that loop or nest deep."""

import base64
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


def encoded(data: bytes, filters: list[str], parms: str = "", size: int | None = None) -> bytes:
	"""An embedded file stream encoded with the given filters, the first applied last, as a PDF lists them; with
	``parms`` as written after /DecodeParms."""
	body = data
	for name in reversed(filters):
		if name == "/FlateDecode":
			body = zlib.compress(body, 9)
		elif name == "/ASCIIHexDecode":
			body = body.hex().encode() + b">"
		elif name == "/ASCII85Decode":
			body = base64.a85encode(body) + b"~>"
		elif name == "/LZWDecode":
			body = lzw(body)
		elif name == "/RunLengthDecode":
			body = run_length(body)
	listed = b"/Filter [" + b" ".join(name.encode() for name in filters) + b"] " if filters else b""
	decode = f"/DecodeParms {parms} ".encode() if parms else b""
	declared = f"/Params << /Size {size} >> ".encode() if size is not None else b""
	return (
		b"<< /Type /EmbeddedFile "
		+ listed
		+ decode
		+ declared
		+ f"/Length {len(body)} >>\nstream\n".encode()
		+ body
		+ b"\nendstream"
	)


def png(data: bytes, columns: int, kinds: tuple[int, ...] = (2,), step: int = 1) -> bytes:
	"""Rows of ``columns`` bytes, padded with blanks, each with a PNG predictor applied, taking ``kinds`` in turn:
	0 none, 1 Sub, 2 Up, 3 Average, 4 Paeth; ``step`` bytes per pixel."""
	rows = [data[start : start + columns].ljust(columns, b" ") for start in range(0, len(data), columns)]
	out = bytearray()
	previous = bytes(columns)
	for number, row in enumerate(rows):
		kind = kinds[number % len(kinds)]
		out.append(kind)
		for index, value in enumerate(row):
			left = row[index - step] if index >= step else 0
			above = previous[index]
			corner = previous[index - step] if index >= step else 0
			guess = left + above - corner
			paeth = min(
				(abs(guess - left), 0, left), (abs(guess - above), 1, above), (abs(guess - corner), 2, corner)
			)[2]
			base = (0, left, above, (left + above) // 2, paeth)[kind]
			out.append((value - base) % 256)
		previous = row
	return bytes(out)


def png_up(data: bytes, columns: int) -> bytes:
	return png(data, columns)


def run_length(data: bytes) -> bytes:
	"""RunLengthDecode as a PDF writes it, every byte as a run of one, runs of 128 equal bytes as two bytes."""
	out = bytearray()
	index = 0
	while index < len(data):
		if data[index : index + 128] == bytes([data[index]]) * 128:
			out += bytes([129, data[index]])
			index += 128
		else:
			out += bytes([0, data[index]])
			index += 1
	return bytes(out + b"\x80")


def lzw(data: bytes) -> bytes:
	"""LZW as the PDF filter LZWDecode writes it, for data short enough that its table stays below 512 entries:
	9 bit codes, clear code 256, end of data 257."""
	table = {bytes([value]): value for value in range(256)}
	codes = [256]
	width_next, current = 258, b""
	for value in data:
		candidate = current + bytes([value])
		if candidate in table:
			current = candidate
			continue
		codes.append(table[current])
		table[candidate] = width_next
		width_next += 1
		current = bytes([value])
	if current:
		codes.append(table[current])
	codes.append(257)
	size, out, buffer, filled = 9, bytearray(), 0, 0
	for index, code in enumerate(codes):
		buffer = (buffer << size) | code
		filled += size
		while filled >= 8:
			filled -= 8
			out.append((buffer >> filled) & 0xFF)
		if 258 + index >= (1 << size) - 1 and size < 12:
			size += 1
	if filled:
		out.append((buffer << (8 - filled)) & 0xFF)
	return bytes(out)
