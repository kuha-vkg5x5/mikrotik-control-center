from ui_style import FIXED, round_widgets


def make_widget(class_name, children=(), height=28, fail=False):
    """Створює фальшивий елемент із потрібною назвою класу."""
    def configure(self, **kw):
        if fail:
            raise ValueError("no corner_radius")
        self.radius = kw["corner_radius"]

    cls = type(class_name, (), {
        "winfo_children": lambda self: list(children),
        "cget": lambda self, key: height,
        "configure": configure,
        "radius": None,
    })
    return cls()


def test_button_becomes_pill():
    btn = make_widget("CTkButton", height=28)
    root = make_widget("CTk", [btn])
    round_widgets(root)
    assert btn.radius == 14


def test_tall_button_gets_bigger_radius():
    btn = make_widget("CTkButton", height=40)
    round_widgets(make_widget("CTk", [btn]))
    assert btn.radius == 20


def test_entry_and_optionmenu_are_pills():
    entry = make_widget("CTkEntry", height=28)
    menu = make_widget("CTkOptionMenu", height=30)
    round_widgets(make_widget("CTk", [entry, menu]))
    assert (entry.radius, menu.radius) == (14, 15)


def test_frames_tabs_textbox_get_fixed_radius():
    frame = make_widget("CTkFrame")
    tabs = make_widget("CTkTabview")
    box = make_widget("CTkTextbox")
    round_widgets(make_widget("CTk", [frame, tabs, box]))
    assert frame.radius == FIXED["CTkFrame"]
    assert tabs.radius == FIXED["CTkTabview"]
    assert box.radius == FIXED["CTkTextbox"]


def test_nested_widgets_are_reached():
    inner = make_widget("CTkButton", height=28)
    outer = make_widget("CTkFrame", [inner])
    round_widgets(make_widget("CTk", [outer]))
    assert inner.radius == 14


def test_unknown_widget_is_untouched():
    label = make_widget("CTkLabel")
    round_widgets(make_widget("CTk", [label]))
    assert label.radius is None


def test_widget_that_fails_does_not_stop_the_rest():
    bad = make_widget("CTkButton", fail=True)
    good = make_widget("CTkButton", height=28)
    round_widgets(make_widget("CTk", [bad, good]))
    assert good.radius == 14


def test_returns_number_of_changed_widgets():
    root = make_widget("CTk", [make_widget("CTkButton"), make_widget("CTkLabel"), make_widget("CTkFrame")])
    assert round_widgets(root) == 2
