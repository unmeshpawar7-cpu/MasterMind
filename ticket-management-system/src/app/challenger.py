"""Champion and challenger (Module 29): should the new model replace the one in production?"""


def decide(champion_acc: float, challenger_acc: float, agreement: float,
           margin: float = 0.02, min_agreement: float = 0.8) -> str:
    """"keep" unless the challenger is better by margin; "review" if it also behaves very differently in shadow."""
    if challenger_acc - champion_acc < margin:
        return "keep"
    return "promote" if agreement >= min_agreement else "review"
