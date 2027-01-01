import os
import sys
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
import rounded  # noqa: E402
from fakes import button_fill  # noqa: E402

LOOK = {'behind': '#101010', 'fill': '#303030', 'fore': '#f0f0f0', 'edge': '#606060', 'hot': '#404040', 'ring': '#00ff00',
        'off': ('#202020', '#282828', '#707070')}


def color(image, x, y):
    return '#%02x%02x%02x' % image.get(x, y)


class RoundedCase(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('400x300-3000-3000')
        self.root.update()
        self.addCleanup(self.root.destroy)


class RoundButtonTest(RoundedCase):
    def setUp(self):
        super().setUp()
        self.pressed = []
        self.button = rounded.RoundButton(self.root, 'Send', ('Segoe UI', 10), lambda: self.pressed.append(1), round, **LOOK)
        self.button.pack()
        self.root.update()

    def face(self, x, y):
        return '#%02x%02x%02x' % self.root.tk.splitlist(self.root.tk.call(self.button['image'], 'get', x, y))

    def click(self, x=5, y=5):
        self.button.event_generate('<ButtonPress-1>', x=x, y=y)
        self.button.event_generate('<ButtonRelease-1>', x=x, y=y)

    def test_corner_shows_what_is_behind_and_edges_are_drawn(self):
        w, h = self.button.winfo_width(), self.button.winfo_height()
        for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            self.assertEqual(self.face(x, y), LOOK['behind'])
        self.assertEqual((self.face(w // 2, 0), self.face(0, h // 2)), (LOOK['edge'],) * 2)
        self.assertEqual(button_fill(self.button), LOOK['fill'])

    def test_click_inside_and_space_press_it(self):
        self.click()
        self.assertEqual(len(self.pressed), 1)
        self.click(x=-20)
        self.assertEqual(len(self.pressed), 1)
        self.button.focus_force()
        self.root.update()
        self.button.event_generate('<space>')
        self.assertEqual(len(self.pressed), 2)

    def test_release_of_a_press_made_elsewhere_does_nothing(self):
        self.button.event_generate('<ButtonRelease-1>', x=5, y=5)
        self.assertEqual(self.pressed, [])

    def test_disabled_button_does_nothing_and_looks_dim(self):
        size = self.button.winfo_reqwidth(), self.button.winfo_reqheight()
        self.button.configure(state='disabled')
        self.click()
        self.button.invoke()
        self.assertEqual(self.pressed, [])
        self.assertEqual((button_fill(self.button), self.button['fg']), (LOOK['off'][0], LOOK['off'][2]))
        self.assertEqual((self.button['state'], str(self.button['takefocus']), str(self.button['cursor'])), ('disabled', '0', 'arrow'))
        self.assertEqual((self.button.winfo_reqwidth(), self.button.winfo_reqheight()), size)
        self.button.configure(state='normal')
        self.button.invoke()
        self.assertEqual((len(self.pressed), button_fill(self.button)), (1, LOOK['fill']))

    def test_hover_and_focus_change_the_picture(self):
        self.button.event_generate('<Enter>')
        self.assertEqual(button_fill(self.button), LOOK['hot'])
        self.button.event_generate('<Leave>')
        self.assertEqual(button_fill(self.button), LOOK['fill'])
        middle = self.button.winfo_reqheight() // 2
        self.button.event_generate('<FocusIn>')
        self.assertEqual([self.face(x, middle) for x in range(3)], [LOOK['ring'], LOOK['ring'], LOOK['fill']])
        self.button.event_generate('<FocusOut>')
        self.assertEqual([self.face(x, middle) for x in range(2)], [LOOK['edge'], LOOK['fill']])

    def test_a_filled_button_shows_its_ring_only_after_tab(self):
        look = {k: v for k, v in LOOK.items() if k != 'edge'}
        button = rounded.RoundButton(self.root, 'OK', ('Segoe UI', 10), lambda: None, round, **look)
        button.pack()
        self.root.update()
        plain = button['image']
        button.event_generate('<FocusIn>')
        self.assertEqual(button['image'], plain)
        button.event_generate('<FocusOut>')
        button.event_generate('<<NextWindow>>')
        button.event_generate('<FocusIn>')
        self.assertNotEqual(button['image'], plain)

    def test_press_shows_until_the_button_is_released_or_the_pointer_leaves(self):
        down = rounded.mix(LOOK['hot'], LOOK['fore'], rounded.PRESSED)
        self.button.event_generate('<Enter>')
        self.button.event_generate('<ButtonPress-1>', x=5, y=5)
        self.assertEqual(button_fill(self.button), down)
        self.button.event_generate('<Leave>')
        self.assertEqual(button_fill(self.button), LOOK['fill'])
        self.button.event_generate('<Enter>')
        self.assertEqual(button_fill(self.button), down)
        self.button.event_generate('<ButtonRelease-1>', x=5, y=5)
        self.assertEqual((button_fill(self.button), len(self.pressed)), (LOOK['hot'], 1))
        self.button.configure(state='disabled')
        self.button.event_generate('<ButtonPress-1>', x=5, y=5)
        self.assertEqual(button_fill(self.button), LOOK['off'][0])

    def test_senseless_font_height_does_not_stop_the_tool(self):
        """Tk returns millions of pixels for a font once the window that holds the tool is gone."""
        drawn = []
        with mock.patch.object(rounded, 'rounded_image', lambda _master, w, h, radius, *_look, **_more: drawn.append((w, radius))):
            self.button._letters = mock.Mock(measure=lambda _text: 32, metrics=lambda _key: 4_800_000)
            self.button._area = None
            self.button._paint()
        self.assertLess(drawn[0][1], drawn[0][0])

    def test_stretched_button_is_drawn_at_its_new_size(self):
        self.button.pack(fill='x')
        self.root.update()
        w, h = self.button.winfo_width(), self.button.winfo_height()
        self.assertGreater(w, self.button.winfo_reqwidth() - 1)
        self.assertEqual(self.face(w - 1, 0), LOOK['behind'])
        self.assertEqual(self.face(w - 1, h // 2), LOOK['edge'])


class RoundBoxTest(RoundedCase):
    def test_box_follows_its_content_and_changes_edge(self):
        box = rounded.RoundBox(self.root, '#101010', '#303030', '#606060', round)
        inside = tk.Frame(box, bg='#303030', width=200, height=80)
        inside.pack(padx=box.inset, pady=box.inset)
        box.pack()
        self.root.update()
        self.assertEqual((box.winfo_width(), box.winfo_height()), (200 + 2 * box.inset, 80 + 2 * box.inset))
        image = box._faces['#606060']
        self.assertEqual((color(image, 0, 0), color(image, 100, 0)), ('#101010', '#606060'))
        self.assertEqual(color(image, box.inset, box.inset), '#303030')
        box.set_edge('#00ff00')
        self.assertEqual(color(box._faces['#00ff00'], 100, 0), '#00ff00')

    def test_picture_gets_round_corners_and_keeps_its_middle(self):
        picture = tk.PhotoImage(master=self.root, width=40, height=30)
        picture.put('#a0b0c0', to=(0, 0, 40, 30))
        image = rounded.rounded_picture(picture, 8, '#101010', '#606060')
        self.assertEqual((image.width(), image.height()), (40, 30))
        self.assertEqual([color(image, *at) for at in ((0, 0), (39, 29), (20, 0), (20, 15))],
                         ['#101010', '#101010', '#606060', '#a0b0c0'])
        self.assertEqual(color(picture, 0, 0), '#a0b0c0')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
