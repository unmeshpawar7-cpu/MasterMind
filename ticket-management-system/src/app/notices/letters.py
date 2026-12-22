TITLES = {1: "Reminder", 2: "Second reminder", 3: "Final notice"}


def render(row, lvl, today):
    return (f"{TITLES[lvl]}: ticket {row['ticket_id']}\n"
            f"To: {row['customer']}\n"
            f"Date: {today.isoformat()}\n\n"
            f"Our records show ticket {row['ticket_id']} (estimate_hours {row['estimate_hours']:.2f}) still needs attention.\n"
            "Please reply within 14 days.\n")
