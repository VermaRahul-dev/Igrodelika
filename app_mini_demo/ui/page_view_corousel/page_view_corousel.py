"""
Demo: StyledPageView and StyledCarousel (Horizontal Virtualization & Snapping).

Demonstrates:
1. StyledPageView:
   - Full-viewport horizontal page swiping with magnetic snapping.
   - Direct widget mode via `add_page(widget)` for onboarding screens.
   - Optional bottom page indicator dots (`show_indicator=True`) with click-to-jump.
   - Programmatic navigation via `prev_page()` and `next_page()`.
2. StyledCarousel:
   - Virtualized horizontal card ribbon backed by a custom `StyledRecycleAdapter`
     (30 items rendered smoothly using a small recycled widget pool).
   - Viewport-relative card width (`item_width_ratio=0.72`) with neighbor peeking
     and center snapping (`snap_to='center'`).
"""
from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledIcon, StyledLabel
#from ui.widgets.adapters import StyledRecycleAdapter
#from ui.widgets.recycle_h import StyledCarousel, StyledPageView
from ui_kit.widgets.recycle.styled_recycle_adapter import StyledRecycleAdapter
from ui_kit.widgets.recycle.styled_page_view import StyledPageView
from ui_kit.widgets.recycle.styled_carousel import StyledCarousel

# ------------------------------------------------------------------ #
#  1. Custom Card & Virtualized Adapter for StyledCarousel
# ------------------------------------------------------------------ #
class CarouselPromoCard(StyledBoxLayout):
    """Reusable card widget pooled by StyledCarousel."""

    def __init__(self, **kwargs):
        super().__init__(
            orientation='vertical',
            justify='center',
            align_items='center',
            style='card',
            padding='16dp',
            spacing='8dp',
            border_width='1dp',
            border_radius='16dp',
            **kwargs,
        )
        self.icon_view = StyledIcon(
            asset='star',
            icon_size='36dp',
            role='primary',
        )
        self.title_lbl = StyledLabel(
            text='',
            style='title',
            halign='center',
            size_hint=(1, None),
            height=dp(28),
        )
        self.title_lbl.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))

        self.sub_lbl = StyledLabel(
            text='',
            style='body-medium',
            halign='center',
            size_hint=(1, None),
            height=dp(22),
        )
        self.sub_lbl.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))

        self.add_widget(self.icon_view)
        self.add_widget(self.title_lbl)
        self.add_widget(self.sub_lbl)


class CarouselCardsAdapter(StyledRecycleAdapter):
    """Virtualized adapter binding dict items to pooled CarouselPromoCard views."""

    def create_view(self, view_type: str):
        return CarouselPromoCard()

    def bind_view(self, view: CarouselPromoCard, index: int, item: dict) -> None:
        view.icon_view.asset = item.get('icon', 'star')
        view.title_lbl.text = item.get('title', '')
        view.sub_lbl.text = item.get('subtitle', '')


# ------------------------------------------------------------------ #
#  2. Demo Application
# ------------------------------------------------------------------ #
class PageViewAndCarouselDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            justify='start',
            style='',
            padding='16dp',
            spacing='12dp',
            size_hint=(1, 1),
        )

        # --- Section 1: StyledPageView (Direct Pages + Dots Indicator) ---
        header_row = StyledBoxLayout(
            orientation='horizontal',
            justify='start',
            align_items='center',
            style='',
            spacing='8dp',
            size_hint_y=None,
            height=dp(40),
        )
        header_row.add_widget(StyledLabel(
            text='1. StyledPageView (Swipe or click dots)',
            style='title',
            size_hint=(1, 1),
        ))
        header_row.add_widget(StyledButton(
            text='Prev',
            style='outlined-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self.page_view.prev_page(),
        ))
        header_row.add_widget(StyledButton(
            text='Next',
            style='tonal-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self.page_view.next_page(),
        ))
        root.add_widget(header_row)

        self.page_view = StyledPageView(
            show_indicator=True,
            size_hint=(1, 0.48),
        )

        pages_data = [
            ('rocket-launch-outline', 'Welcome to UI Kit', 'Swipe left or right to explore pages'),
            ('palette-outline', 'Material 3 Themes', 'Dynamic color palettes & instant switching'),
            ('cellphone-link', 'HiDPI Ready', 'Crisp dp & sp scaling across all screens'),
            ('lightning-bolt-outline', 'Virtualized Lists', 'Smooth 60 FPS scrolling with view pooling'),
        ]
        for icon_name, title, desc in pages_data:
            page = StyledBoxLayout(
                orientation='vertical',
                justify='center',
                align_items='center',
                style='container',
                padding='20dp',
                spacing='8dp',
                border_width='1dp',
                border_radius='16dp',
            )
            page.add_widget(StyledIcon(asset=icon_name, icon_size='48dp', role='primary'))

            lbl_t = StyledLabel(text=title, style='title', halign='center', size_hint=(1, None), height=dp(32))
            lbl_t.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))

            lbl_d = StyledLabel(text=desc, style='body-medium', halign='center', size_hint=(1, None), height=dp(24))
            lbl_d.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))

            page.add_widget(lbl_t)
            page.add_widget(lbl_d)
            self.page_view.add_page(page)

        root.add_widget(self.page_view)

        # --- Section 2: StyledCarousel (Virtualized Adapter with 30 Cards) ---
        root.add_widget(StyledLabel(
            text='2. StyledCarousel (30 virtualized cards, center snap)',
            style='title',
            size_hint_y=None,
            height=dp(32),
        ))

        icons = ['compass-outline', 'weather-sunny', 'music-note', 'camera-outline', 'heart-outline']
        carousel_items = [
            {
                'icon': icons[i % len(icons)],
                'title': f'Feature Card #{i + 1}',
                'subtitle': f'Recycled item index {i}',
            }
            for i in range(30)
        ]

        adapter = CarouselCardsAdapter(carousel_items)
        self.carousel = StyledCarousel(
            adapter=adapter,
            item_width_ratio=0.72,
            spacing='12dp',
            snap_to='center',
            show_indicator=False,
            size_hint=(1, 0.42),
        )
        root.add_widget(self.carousel)

        # --- Status Bar ---
        self.status_label = StyledLabel(
            text='Page: 1 / 4  |  Carousel card: 1 / 30',
            style='body-medium',
            size_hint_y=None,
            height=dp(28),
        )
        root.add_widget(self.status_label)

        self.page_view.bind(current_page=self._update_status)
        self.carousel.bind(current_index=self._update_status)

        return root

    def _update_status(self, *a):
        p_idx = int(self.page_view.current_page) + 1
        c_idx = int(self.carousel.current_index) + 1
        self.status_label.text = (
            f'Page: {p_idx} / {self.page_view.page_count}  |  '
            f'Carousel card: {c_idx} / {self.carousel.item_count}'
        )


if __name__ == '__main__':
    PageViewAndCarouselDemoApp().run()
