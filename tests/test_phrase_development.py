import unittest
from fractions import Fraction as F
from scripts.phrase_development import category, choose, heads, sketches
from scripts.phrase_transitions import Key, relation, upper_line


class PhraseStudy(unittest.TestCase):
    def test_tie_and_upper_chord(self):
        line = upper_line([[(0,60,4,False),(0,64,4,False)],
                           [(0,64,2,True),(2,62,2,False)]],F(4),Key(0,False))
        self.assertEqual([(n.midi,n.dur) for n in line],[(64,6),(62,2)])

    def test_disjoint_features_and_control(self):
        def line(notes):
            return heads([[(F(1),[n]) for n in notes.split()]],F(4),Key(0,False))
        theme = line('C4 D4 E4 D4')
        echo = line('D4 E4 F#4 E4')
        other = line('E4 D4 C4 B3')
        self.assertEqual(category(relation(theme,echo)),[1,0,0,0,0])
        self.assertEqual(category(relation(theme,other)),[0,0,1,0,0])
        model = dict(adjacent=relation(theme,echo),shifted=relation(theme,other))
        self.assertEqual(choose(theme,[other,echo],model)[0],1)
        self.assertEqual(choose(theme,[echo,other],model)[0],0)

    def test_complete_scores_with_a_return_and_a_new_ending(self):
        book = sketches()
        self.assertEqual(len(book),3)
        for meter,bars in book.items():
            self.assertEqual(len(bars),16)
            self.assertEqual(bars[0][0],bars[12][0])
            self.assertNotEqual(bars[3][0],bars[15][0])
            self.assertGreater(len(bars[4][0]),1)
            for options,bass,chords,_ in bars:
                for events in [*options,bass,chords]:
                    self.assertEqual(sum(d for d,_ in events),4*F(meter))
