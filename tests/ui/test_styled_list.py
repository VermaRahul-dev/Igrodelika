"""StyledList / StyledListItem: логика выбора, добавления, удаления, режимов."""
from __future__ import annotations

import pytest

from ui_kit import StyledList, StyledListItem


# --- add / remove / clear --------------------------------------------- #

def test_add_item_returns_item():
    lst = StyledList()
    item = lst.add_item('First', value=1)
    assert isinstance(item, StyledListItem)
    assert item.text == 'First'
    assert item.value == 1
    assert item.item_id == '1'


def test_add_item_auto_id():
    lst = StyledList()
    item = lst.add_item('NoValue')
    assert item.item_id.startswith('item-')


def test_add_item_auto_select_flag_default():
    lst = StyledList()
    item = lst.add_item('A', value='a')
    assert item.auto_select_on_click is True


def test_add_item_custom_flags():
    lst = StyledList()
    item = lst.add_item('A', value='a', selectable=False, auto_select_on_click=False)
    assert item.selectable is False
    assert item.auto_select_on_click is False


def test_remove_item():
    lst = StyledList()
    a = lst.add_item('A', value='a')
    b = lst.add_item('B', value='b')
    lst._on_item_release(b)
    lst.remove_item(b)
    assert b not in lst._items
    assert lst.selection == []


def test_clear():
    lst = StyledList()
    lst.add_item('A', value='a')
    lst.add_item('B', value='b')
    lst.clear()
    assert lst._items == []
    assert lst.selection == []



# --- single (radio) mode ---------------------------------------------- #

def test_single_click_selects_and_replaces():
    lst = StyledList(selection_mode='single')
    a = lst.add_item('A', value='a')
    b = lst.add_item('B', value='b')
    lst._on_item_release(a)
    lst._on_item_release(b)
    assert a.selected is False
    assert b.selected is True
    assert lst.selection == ['b']


def test_single_click_on_selected_keeps_it():
    lst = StyledList(selection_mode='single')
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert a.selected is True
    lst._on_item_release(a)                # повторный клик
    assert a.selected is True
    assert lst.selection == ['a']


# --- single-toggle mode ----------------------------------------------- #

def test_single_toggle_click_deselects_on_reclick():
    lst = StyledList(selection_mode='single-toggle')
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert a.selected is True
    lst._on_item_release(a)                # повторный клик
    assert a.selected is False
    assert lst.selection == []


def test_single_toggle_switches_selection():
    lst = StyledList(selection_mode='single-toggle')
    a = lst.add_item('A', value='a')
    b = lst.add_item('B', value='b')
    lst._on_item_release(a)
    lst._on_item_release(b)
    assert a.selected is False
    assert b.selected is True
    assert lst.selection == ['b']


def test_single_toggle_emits_on_deselect():
    lst = StyledList(selection_mode='single-toggle')
    seen = []
    lst.bind(on_selection_change=lambda *_: seen.append(list(lst.selection)))
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)                # select -> ['a']
    lst._on_item_release(a)                # deselect -> []
    assert seen == [['a'], []]


# --- none mode -------------------------------------------------------- #

def test_none_mode_click_does_not_select():
    lst = StyledList(selection_mode='none')
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert a.selected is False
    assert lst.selection == []


def test_none_mode_switching_clears_selection():
    lst = StyledList(selection_mode='single')
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert a.selected is True
    lst.selection_mode = 'none'
    assert a.selected is False
    assert lst.selection == []


# --- auto_select_on_click=False --------------------------------------- #

def test_auto_select_false_click_does_not_select():
    lst = StyledList()
    item = lst.add_item('A', value='a', auto_select_on_click=False)
    lst._on_item_release(item)
    assert item.selected is False
    assert lst.selection == []


# --- programmatic select / clear -------------------------------------- #

def test_programmatic_select_by_value():
    lst = StyledList()
    a = lst.add_item('A', value='a')
    lst.select('a')
    assert a.selected is True
    assert lst.selection == ['a']


def test_programmatic_select_by_item_id():
    lst = StyledList()
    a = lst.add_item('A', value='a', item_id='alpha')
    lst.select('alpha')
    assert a.selected is True


def test_clear_selection():
    lst = StyledList()
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert a.selected is True
    lst.clear_selection()
    assert a.selected is False
    assert lst.selection == []


# --- event emission --------------------------------------------------- #

def test_selection_event_fires_on_change():
    lst = StyledList()
    seen = []
    lst.bind(on_selection_change=lambda *_: seen.append(list(lst.selection)))
    a = lst.add_item('A', value='a')
    lst._on_item_release(a)
    assert seen == [['a']]