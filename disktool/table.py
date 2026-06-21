from typing import Iterable


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    units = ["KB", "MB", "GB", "TB", "PB"]
    size = num_bytes / 1024
    for unit in units:
        if size < 1024:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} EB"


def _pad(text: str, width: int) -> str:
    text = str(text)
    text_len = sum(2 if ord(c) > 127 else 1 for c in text)
    if text_len >= width:
        return text
    return text + " " * (width - text_len)


def print_table(
    headers: list[str],
    rows: Iterable[list[any]],
    column_widths: list[int] | None = None,
) -> None:
    rows = list(rows)
    if column_widths is None:
        column_widths = []
        for i, header in enumerate(headers):
            max_w = sum(2 if ord(c) > 127 else 1 for c in str(header))
            for row in rows:
                if i < len(row):
                    w = sum(2 if ord(c) > 127 else 1 for c in str(row[i]))
                    if w > max_w:
                        max_w = w
            column_widths.append(min(max_w + 2, 60))

    total_width = sum(column_widths) + len(headers) - 1
    sep_line = "-" * total_width

    header_row = "|".join(
        _pad(h, w) for h, w in zip(headers, column_widths)
    )
    print(sep_line)
    print(header_row)
    print(sep_line)
    for row in rows:
        print("|".join(_pad(str(v), w) for v, w in zip(row, column_widths)))
    print(sep_line)


def print_section(title: str) -> None:
    print()
    print(f"=== {title} ===")
    print()
