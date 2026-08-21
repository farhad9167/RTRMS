import json
import threading

try:
    import win32print
except ImportError:
    win32print = None


def send_to_printer(printer_name, text_bytes, on_result=None):
    """
    Fires the print job in a background thread so a slow/offline printer never
    delays order confirmation. If on_result is given, it's called with True/False
    once the job finishes (or immediately with False if no printer is configured
    or pywin32 isn't available, e.g. when testing off Windows).
    """
    if not win32print or not printer_name:
        if on_result:
            on_result(False)
        return

    def _do_print():
        success = False
        try:
            hPrinter = win32print.OpenPrinter(printer_name)
            try:
                hJob = win32print.StartDocPrinter(hPrinter, 1, ("RTRMS Order", None, "RAW"))
                win32print.StartPagePrinter(hPrinter)
                win32print.WritePrinter(hPrinter, text_bytes)
                win32print.EndPagePrinter(hPrinter)
                win32print.EndDocPrinter(hPrinter)
                success = True
            finally:
                win32print.ClosePrinter(hPrinter)
        except Exception as e:
            print(f"❌ Print Error: {e}")
            success = False
        finally:
            if on_result:
                on_result(success)

    threading.Thread(target=_do_print, daemon=True).start()


def generate_receipt(order, restaurant_name, currency_symbol, ticket_type="KITCHEN", payment_method="N/A"):
    try:
        items = json.loads(order.items)
    except Exception:
        items = []

    INIT = b'\x1b\x40'
    CENTER = b'\x1b\x61\x01'
    LEFT = b'\x1b\x61\x00'
    BOLD_ON = b'\x1b\x45\x01'
    BOLD_OFF = b'\x1b\x45\x00'
    LARGE_ON = b'\x1d\x21\x11'
    LARGE_OFF = b'\x1d\x21\x00'
    CUT = b'\x1d\x56\x41'

    content = INIT + CENTER + BOLD_ON + LARGE_ON
    content += f"{restaurant_name}\n".encode('utf-8', errors='replace')
    content += f"{ticket_type} TICKET\n".encode('utf-8')
    content += LARGE_OFF + BOLD_OFF + b"================================\n"
    content += LEFT + BOLD_ON
    content += f"Table: {order.table_no} | {order.dining_mode}\n".encode('utf-8')
    content += BOLD_OFF + f"Time: {order.created_at}\n".encode('utf-8')
    content += b"--------------------------------\n"
    for item in items:
        content += f"{item['count']} x {item['name']}\n".encode('utf-8', errors='replace')
    content += b"--------------------------------\n"
    if ticket_type == "CUSTOMER":
        content += BOLD_ON + f"TOTAL: {currency_symbol}{order.total_price}\n".encode('utf-8')
        content += f"Payment: {payment_method}\n".encode('utf-8') + BOLD_OFF
    content += b"\n\n\n\n" + CUT
    return content
