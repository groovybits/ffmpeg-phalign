# SPDX-License-Identifier: LGPL-2.1-or-later
"""Repeat the paired check with two additional GOP limits and shifted windows."""
import extra

if __name__ == '__main__':
    extra.WINDOWS = {'crew': 103, 'bus': 102}
    extra.POSITIONS = (6, 10, 14, 29, 33, 38)
    extra.LENGTHS = (10, 20)
    extra.main()
