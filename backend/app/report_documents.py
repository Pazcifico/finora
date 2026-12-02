import csv
from datetime import date, datetime
from decimal import Decimal
from html import escape
from io import BytesIO, StringIO
from pathlib import Path

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.chart import BarChart, Reference  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]
from reportlab import __file__ as reportlab_path  # type: ignore[import-untyped]
from reportlab.lib import colors  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]
from reportlab.lib.styles import ParagraphStyle  # type: ignore[import-untyped]
from reportlab.pdfbase import pdfmetrics  # type: ignore[import-untyped]
from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-untyped]
from reportlab.platypus import (  # type: ignore[import-untyped]
    Flowable,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from app.report_schemas import DocumentFormat, ReportDocument

EN = {
    "income_expense": "Income and expenses",
    "cash_flow": "Cash flow",
    "accounts": "Account movements",
    "categories": "Expenses by category",
    "transactions": "Transactions",
    "transfers": "Transfers",
    "budgets": "Budget performance",
    "goals": "Financial goals",
    "planning": "Cash planning",
    "actual": "Actual cash activity",
    "projected": "Projected cash",
    "hypothetical": "Hypothetical scenario",
    "income": "Income",
    "expense": "Expenses",
    "net": "Net cash result",
    "moved": "Transferred",
    "account": "Account",
    "category": "Category",
    "source": "Source account",
    "destination": "Destination",
    "date": "Date",
    "description": "Description",
    "direction": "Direction",
    "amount": "Amount",
    "status": "Status",
    "notes": "Notes",
    "posted": "Posted",
    "cancelled": "Cancelled",
    "month": "Month",
    "start": "Start",
    "end": "End",
    "share": "Share %",
    "name": "Name",
    "inbound": "Transfers in",
    "outbound": "Transfers out",
    "change": "Net movement",
    "planned": "Planned",
    "spent": "Spent",
    "remaining": "Remaining",
    "excess": "Excess",
    "due": "Due",
    "target": "Target",
    "saved": "Contributed",
    "progress": "Progress %",
    "opening": "Current cash",
    "known": "Scheduled",
    "estimate": "Estimated",
    "base": "Base projection",
    "scenario": "Hypothetical",
    "active": "Active",
    "paused": "Paused",
    "completed": "Completed",
    "summary": "Summary",
    "method": "Methodology",
    "series": "Monthly series",
    "previous": "Comparison",
    "delta": "Change",
    "percent": "Change %",
    "metric": "Indicator",
    "value": "Value",
    "generated": "Generated",
    "page": "Page",
    "empty": "No matching records.",
}
PT = {
    "income_expense": "Receitas e despesas",
    "cash_flow": "Fluxo de caixa",
    "accounts": "Movimentações por conta",
    "categories": "Despesas por categoria",
    "transactions": "Transações",
    "transfers": "Transferências",
    "budgets": "Execução orçamentária",
    "goals": "Metas financeiras",
    "planning": "Planejamento de caixa",
    "actual": "Movimentações realizadas",
    "projected": "Caixa projetado",
    "hypothetical": "Cenário hipotético",
    "income": "Receitas",
    "expense": "Despesas",
    "net": "Resultado líquido de caixa",
    "moved": "Transferido",
    "account": "Conta",
    "category": "Categoria",
    "source": "Conta de origem",
    "destination": "Destino",
    "date": "Data",
    "description": "Descrição",
    "direction": "Tipo",
    "amount": "Valor",
    "status": "Estado",
    "notes": "Observações",
    "posted": "Realizado",
    "cancelled": "Cancelado",
    "month": "Mês",
    "start": "Início",
    "end": "Fim",
    "share": "Participação %",
    "name": "Nome",
    "inbound": "Transferências recebidas",
    "outbound": "Transferências enviadas",
    "change": "Movimentação líquida",
    "planned": "Planejado",
    "spent": "Realizado",
    "remaining": "Restante",
    "excess": "Excesso",
    "due": "Prazo",
    "target": "Objetivo",
    "saved": "Contribuído",
    "progress": "Progresso %",
    "opening": "Caixa atual",
    "known": "Programado",
    "estimate": "Estimado",
    "base": "Projeção base",
    "scenario": "Hipotético",
    "active": "Ativa",
    "paused": "Pausada",
    "completed": "Concluída",
    "summary": "Resumo",
    "method": "Metodologia",
    "series": "Série mensal",
    "previous": "Comparação",
    "delta": "Variação",
    "percent": "Variação %",
    "metric": "Indicador",
    "value": "Valor",
    "generated": "Gerado",
    "page": "Página",
    "empty": "Nenhum registro encontrado.",
}

MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
}
FONT_FOLDER = Path(str(reportlab_path)).parent / "fonts"
pdfmetrics.registerFont(TTFont("FinoraSans", str(FONT_FOLDER / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("FinoraBold", str(FONT_FOLDER / "VeraBd.ttf")))


def csv_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value


def csv_document(data: ReportDocument, org: str, generated: str) -> bytes:
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
    fields = [
        "section",
        "record",
        "organization",
        "currency",
        "start",
        "end",
        "generated",
        "metric",
        "value",
        "previous",
        "delta",
        "percent",
        "comparison_start",
        "comparison_end",
    ]
    extras = [column.key for column in data.columns if column.key not in fields]
    header = fields + extras
    writer.writerow(header)

    def write(values: dict[str, str | None]) -> None:
        writer.writerow([values.get(key) for key in header])

    context = {
        "organization": csv_text(org),
        "currency": data.currency,
        "start": data.start,
        "end": data.end,
        "generated": generated,
        "comparison_start": data.comparison[0] if data.comparison else None,
        "comparison_end": data.comparison[1] if data.comparison else None,
    }
    for metric in data.metrics:
        write(
            {
                **context,
                "section": "summary",
                "record": data.source,
                "metric": metric.key,
                "value": metric.value,
                "previous": metric.previous,
                "delta": metric.delta,
                "percent": metric.percent,
            }
        )
    for row in data.rows:
        values = {
            column.key: csv_text(value) if value is not None and column.type == "text" else value
            for column, value in zip(data.columns, row, strict=True)
        }
        write({**context, "section": "detail", "record": data.source, **values})
    return buffer.getvalue().encode("utf-8-sig")


def methodology(locale: str) -> str:
    if locale == "pt-BR":
        return (
            "Valores em uma moeda. Os indicadores operacionais "
            "excluem transferências e cancelamentos. "
            "Projeções são estimativas de caixa. Intervalos inclusivos. "
            "Percentuais sem denominador aparecem em branco. "
            "Valores sem representação binária exata ou acima de 15 dígitos "
            "significativos são texto no XLSX."
        )
    return (
        "Values use one currency. Operating metrics exclude transfers and cancellations. "
        "Forecasts are cash estimates. Date ranges are inclusive. "
        "A zero baseline has no percentage. Amounts without an exact binary "
        "representation or with more than 15 significant digits are text in XLSX."
    )


def xlsx_document(data: ReportDocument, org: str, generated: str, locale: str) -> bytes:
    labels = PT if locale == "pt-BR" else EN
    workbook = Workbook()
    summary = workbook.active
    summary.title = labels["summary"]

    def furnish(
        sheet: object, header: list[str], rows: list[list[str | None]], types: list[str]
    ) -> None:
        # Worksheet is provided by openpyxl, whose package is untyped.
        from typing import Any, cast

        ws = cast(Any, sheet)
        for index, label in enumerate(header, 1):
            cell = ws.cell(1, index, label)
            cell.fill, cell.font = (
                PatternFill("solid", fgColor="132B3A"),
                Font(color="FFFFFF", bold=True),
            )
            ws.column_dimensions[get_column_letter(index)].width = (
                24 if types[index - 1] != "text" else 30
            )
        for index, row in enumerate(rows, 2):
            for column, (value, kind) in enumerate(zip(row, types, strict=True), 1):
                if value is None:
                    continue
                cell = ws.cell(index, column)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if kind == "date":
                    cell.value = date.fromisoformat(value)
                    cell.number_format = "yyyy-mm-dd"
                elif kind in ("money", "percent") and exact_excel(Decimal(value)):
                    cell.value = Decimal(value)
                    cell.number_format = (
                        f'#,##0.00 "{data.currency}"' if kind == "money" else '0.00"%"'
                    )
                else:
                    clean = "".join(
                        char for char in value if char.isprintable() or char in "\r\n\t"
                    )
                    cell.value, cell.data_type = clean, "s"
                    cell.number_format = "@"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    furnish(
        summary,
        [labels[key] for key in ("metric", "value", "previous", "delta", "percent")],
        [
            [labels[metric.key], metric.value, metric.previous, metric.delta, metric.percent]
            for metric in data.metrics
        ],
        ["text", "money", "money", "money", "percent"],
    )
    details = workbook.create_sheet(labels[data.kind])
    furnish(
        details,
        [labels[column.key] for column in data.columns],
        [
            [
                localized(value, column.key, labels)
                for column, value in zip(data.columns, row, strict=True)
            ]
            for row in data.rows
        ],
        [column.type for column in data.columns],
    )
    if data.trend and data.kind != "planning" and data.kind not in ("cash_flow", "income_expense"):
        series = workbook.create_sheet(labels["series"])
        furnish(
            series,
            [labels[key] for key in ("month", "income", "expense", "net")],
            data.trend,
            ["date", "money", "money", "money"],
        )
    if (
        data.kind in ("income_expense", "cash_flow")
        and data.rows
        and all(exact_excel(Decimal(amount or "0")) for row in data.rows for amount in row[1:3])
    ):
        chart = BarChart()
        chart.title = labels[data.kind]
        chart.add_data(
            Reference(details, min_col=2, max_col=3, min_row=1, max_row=len(data.rows) + 1),
            titles_from_data=True,
        )
        chart.set_categories(Reference(details, min_col=1, min_row=2, max_row=len(data.rows) + 1))
        details.add_chart(chart, "F2")
    meta = workbook.create_sheet(labels["method"])
    furnish(
        meta,
        ["Finora", labels["value"]],
        [
            ["Organization" if locale == "en-US" else "Organização", org],
            [labels[data.kind], labels[data.source]],
            [labels["start"], data.start],
            [labels["end"], data.end],
            ["Currency" if locale == "en-US" else "Moeda", data.currency],
            [labels["generated"], generated],
            [labels["previous"], " - ".join(data.comparison) if data.comparison else None],
            [labels["method"], methodology(locale)],
        ],
        ["text", "text"],
    )
    meta.column_dimensions["B"].width = 68
    meta.row_dimensions[9].height = 75
    result = BytesIO()
    workbook.save(result)
    return result.getvalue()


def exact_excel(value: Decimal) -> bool:
    # Binary doubles can represent a 2-decimal fraction exactly only in quarter increments.
    return value % Decimal("0.25") == 0 and len(value.normalize().as_tuple().digits) <= 15


def localized(value: str | None, key: str, labels: dict[str, str]) -> str | None:
    if value is not None and key in ("direction", "status"):
        return labels.get(value, value)
    return value


class MetricBars(Flowable):  # type: ignore[misc]
    def __init__(self, metrics: list[tuple[str, Decimal]], width: float) -> None:
        super().__init__()
        self.metrics = metrics[:5]
        self.width = width
        self.height = 22 * len(self.metrics) + 8

    def draw(self) -> None:
        maximum = max((abs(value) for _, value in self.metrics), default=Decimal(1)) or Decimal(1)
        for index, (label, value) in enumerate(self.metrics):
            y = self.height - (index + 1) * 22
            self.canv.setFillColor(colors.HexColor("#172B36"))
            self.canv.setFont("FinoraSans", 8)
            self.canv.drawString(0, y + 2, label)
            self.canv.setFillColor(colors.HexColor("#08775d" if value >= 0 else "#aa303e"))
            self.canv.rect(
                160, y, float(abs(value) / maximum) * (self.width - 165), 9, fill=1, stroke=0
            )


def pdf_document(data: ReportDocument, org: str, generated: str, locale: str) -> bytes:
    labels = PT if locale == "pt-BR" else EN
    result = BytesIO()
    doc = SimpleDocTemplate(
        result, pagesize=A4, leftMargin=38, rightMargin=38, topMargin=70, bottomMargin=44
    )
    width = A4[0] - 76
    title = ParagraphStyle(
        "title",
        fontName="FinoraBold",
        fontSize=19,
        leading=24,
        textColor=colors.HexColor("#132B3A"),
    )
    normal = ParagraphStyle("body", fontName="FinoraSans", fontSize=9, leading=13)
    cell = ParagraphStyle("cell", parent=normal, fontSize=7, leading=10, splitLongWords=True)
    head = ParagraphStyle("head", parent=cell, fontName="FinoraBold", textColor=colors.white)

    def text(value: str | None, style: object = cell) -> object:
        clean = "".join(
            character
            for character in value or ""
            if character.isprintable() or character in "\n\r\t"
        )
        return Paragraph(escape(clean).replace("\n", "<br/>"), style)

    def table(header: list[str], rows: list[list[str | None]], widths: list[float]) -> object:
        item = LongTable(
            [
                [text(label, head) for label in header],
                *[[text(value) for value in row] for row in rows],
            ],
            colWidths=widths,
            repeatRows=1,
            hAlign="LEFT",
        )
        item.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#132B3A")),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#eef4f6")],
                    ),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        return item

    def decorate(canvas: object, document: object) -> None:
        from typing import Any, cast

        drawing = cast(Any, canvas)
        drawing.setTitle(f"Finora | {labels[data.kind]}")
        drawing.setAuthor("Finora")
        drawing.setFillColor(colors.HexColor("#08775d"))
        drawing.roundRect(38, A4[1] - 51, 28, 28, 6, fill=1, stroke=0)
        drawing.setFillColor(colors.white)
        drawing.rect(46, A4[1] - 45, 4, 16, fill=1, stroke=0)
        drawing.rect(47, A4[1] - 33, 12, 4, fill=1, stroke=0)
        drawing.rect(47, A4[1] - 39, 9, 3, fill=1, stroke=0)
        drawing.setFillColor(colors.HexColor("#132B3A"))
        drawing.setFont("FinoraBold", 16)
        drawing.drawString(76, A4[1] - 43, "finora")
        drawing.setStrokeColor(colors.HexColor("#d8e2e9"))
        drawing.line(38, 37, A4[0] - 38, 37)
        drawing.setFont("FinoraSans", 8)
        drawing.drawString(38, 24, f"{labels[data.source]}  |  {data.currency}")
        drawing.drawRightString(A4[0] - 38, 24, f"{labels['page']} {drawing.getPageNumber()}")

    metrics = [
        [labels[item.key], item.value, item.previous, item.delta, item.percent]
        for item in data.metrics
    ]
    content = [
        text(labels[data.kind], title),
        Spacer(1, 8),
        text(org, normal),
        text(f"{data.start} - {data.end} | {data.currency} | {labels[data.source]}", normal),
        text(f"{labels['generated']}: {generated}", normal),
    ]
    if data.comparison:
        content.append(text(f"{labels['previous']}: {' - '.join(data.comparison)}", normal))
    content.extend(
        [
            Spacer(1, 13),
            table(
                [labels[key] for key in ("metric", "value", "previous", "delta", "percent")],
                metrics,
                [138, 110, 109, 106, width - 463],
            ),
            Spacer(1, 14),
            MetricBars([(labels[item.key], Decimal(item.value)) for item in data.metrics], width),
            Spacer(1, 10),
        ]
    )
    if data.rows:
        weights = [
            2.2
            if column.key in ("name", "description", "notes")
            else 1.45
            if column.type == "date"
            else 1.2
            if column.type == "money"
            else 1
            for column in data.columns
        ]
        content.append(
            table(
                [labels[column.key] for column in data.columns],
                [
                    [
                        localized(value, column.key, labels)
                        for value, column in zip(row, data.columns, strict=True)
                    ]
                    for row in data.rows
                ],
                [width * weight / sum(weights) for weight in weights],
            )
        )
    else:
        content.append(text(labels["empty"], normal))
    content.extend([Spacer(1, 14), text(methodology(locale), normal)])
    doc.build(content, onFirstPage=decorate, onLaterPages=decorate)
    return result.getvalue()


def document(
    data: ReportDocument, org: str, generated: datetime, format: DocumentFormat, locale: str
) -> bytes:
    timestamp = generated.isoformat(timespec="seconds")
    if format == "csv":
        return csv_document(data, org, timestamp)
    if format == "xlsx":
        return xlsx_document(data, org, timestamp, locale)
    return pdf_document(data, org, timestamp, locale)
