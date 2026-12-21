"""Regression checks for the uncut High export. No game files needed."""
import unittest
try:
    import numpy as np
except ImportError:
    np=None

@unittest.skipIf(np is None,"Use Blender's bundled Python")
class FullHighTests(unittest.TestCase):
    def test_face_order_and_limits(self):
        from samples.raptor.high_meshlets import partition, encode
        # The first meshlet hits the triangle limit before the vertex limit.
        f=np.vstack((np.tile([0,1,2],(129,1)), np.arange(3,240003).reshape(-1,3)))
        start=0
        for ids,local,spans in partition(f):
            self.assertLessEqual(len(ids),65535)
            self.assertLessEqual(len(local),65535)
            self.assertLessEqual(sum(len(s[0]) for s in spans),65535)
            self.assertTrue(np.array_equal(ids[local],f[start:start+len(local)]))
            pts=np.column_stack([ids%19,ids%13,ids%7])*.001
            blob=encode(pts,spans,2)
            self.assertEqual(len(blob)%16,0)
            for refs,tris in spans:
                self.assertLessEqual(len(refs),128)
                self.assertLessEqual(len(tris),128)
                self.assertLess(max(max(t) for t in tris),len(refs))
            start+=len(local)
        self.assertEqual(start,len(f))
    def test_group_split_preserves_rigid_bone(self):
        from samples.raptor.high_meshlets import partition,encode
        f=np.arange(501).reshape(-1,3)
        ids,local,spans=next(partition(f))
        raw=encode(np.zeros((len(ids),3)),spans,258)
        n=len(spans)
        off=12+n*16+len(f)*4+2*sum(len(s[0]) for s in spans)
        self.assertTrue(np.all(np.frombuffer(raw,'<u2',n,off)==258))
        self.assertEqual(len(local),167)
    def test_preserve_source_degenerates(self):
        from samples.raptor.high_meshlets import quantized
        p=np.array([[0.,0.,0.],[1.,1.,1.],[0.,0.,0.],[.99999,1.,1.]])
        f=np.array([[0,1,2],[0,1,3]])
        _,_,_,decoded=quantized(p,f)
        self.assertTrue(np.array_equal(decoded[0],decoded[2]))
        self.assertTrue(np.allclose(decoded,p,atol=.0002,rtol=0))
