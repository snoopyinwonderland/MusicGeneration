import unittest
from fractions import Fraction as F

from scripts.piano_pair_corpus import texture, melody_state, evaluate
from scripts.paired_piano import adapt, matching, midi, spans, select
from collections import Counter


class PairedPianoTest(unittest.TestCase):
    def test_held_and_tied_notes(self):
        self.assertEqual(melody_state([(0,60,1,False),(1,60,1,True)],10),'2111111100')
        self.assertIsNone(texture([(0,50,1,True)],12))
        self.assertIsNone(texture([(0,50,1,False),(F(1,2),55,1,False)],12))

    def test_register_is_relative(self):
        def sample(p):
            return texture([(0,p,1,False),(1,p+5,1,False),(1,p+9,1,False)],12)
        self.assertEqual(sample(40),sample(47))
        self.assertEqual(sample(40),((0,4,1,0),(4,4,2,2)))

    def test_right_hand_changes_the_preferred_window(self):
        x,y = [(0,4,1,0)],[(0,2,1,0),(2,2,1,2)]
        rows = [('2111','3131',x,y,1),('3131','2111',y,x,1)]
        best = lambda states: matching(rows,states).most_common(1)[0][0]
        self.assertNotEqual(best(('2111','3131')),best(('3131','2111')))

    def test_adaptation_preserves_harmony_and_separation(self):
        h = spans([(1,['G2','B3','D4']),(2,['C3','E3','G3'])])
        bar = adapt([(0,8,3,0),(8,4,2,1)],h,[55]*12)
        self.assertEqual([t for t,d,p in bar],[0,4,8])
        self.assertEqual(bar[0][1],4)
        self.assertTrue(all(midi(p)<55 for _,_,ps in bar for p in ps))
        self.assertEqual(bar[1][2][0],'C3')

    def test_no_matching_meter(self):
        with self.assertRaises(ValueError):
            select([], [('1111',[60]*4)]*2,[()]*2,'4/4',{})

    def test_holdout_excludes_test_file(self):
        a=Counter({('3/4',0,'2',1):10})
        b=Counter({('3/4',0,'2',0):10})
        result=evaluate([a,b])
        self.assertEqual(result['positions'],20)
        self.assertGreater(result['base'],2)
