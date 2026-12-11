from pathlib import Path
import ast
import types
import unittest

base = Path(__file__).resolve().parents[1]
source = (base/'models/cun_supplier_evaluation.py').read_text(encoding='utf-8')
node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)
            and any(isinstance(k, ast.FunctionDef) and k.name == '_cun_has_signed_receipt_for_eval' for k in n.body))

def compare(a, b, precision_rounding=None):
    tol = (precision_rounding or 0.01)/2
    return 0 if abs(a-b) < tol else 1 if a>b else -1

ns = {'float_compare':compare, '_':lambda s:s}
for name in ('_cun_has_signed_receipt_for_eval','_cun_receipt_scope_for_eval'):
    method=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(ast.unparse(method),ns)

class Rs(list):
    def filtered(self,fn): return Rs(e for e in self if fn(e))
    def __getattr__(self,k):
        if k == 'purchase_line_id': return Rs(x.purchase_line_id for x in self)
        raise AttributeError(k)
    def __and__(self,other):return Rs(x for x in self if x in other)

def line(kind,received,ordered=1,downpayment=False,display_type=False):
    return types.SimpleNamespace(display_type=display_type,is_downpayment=downpayment,
        product_id=types.SimpleNamespace(type=kind),product_qty=ordered,qty_received=received,
        product_uom_id=types.SimpleNamespace(rounding=0.01))

def picking(*lines,signed=True,done=True):
    return types.SimpleNamespace(state='done' if done else 'assigned',picking_type_code='incoming',
        location_dest_id=types.SimpleNamespace(usage='internal'),
        move_ids=Rs([types.SimpleNamespace(purchase_line_id=ln) for ln in lines]),
        cun_central_receiver_signature='valid-signature' if signed else None,
        date_done=1)

class Order:
    def __init__(self,lines,receipts=(),service=None,reset_at=None):
        self.order_line=Rs(lines); self.picking_ids=Rs(receipts)
        self.service=service or {};self.cun_supplier_eval_return_reset_at=reset_at
    def ensure_one(self): pass
    def _cun_service_accepted_quantity(self,ln):return self.service.get(id(ln),0)
    def signed(self):return ns['_cun_has_signed_receipt_for_eval'](self)
    def scope(self):return ns['_cun_receipt_scope_for_eval'](self)

class TestReceiptScenarios(unittest.TestCase):
    def test_only_service_complete_without_stock_picking(self):
        svc=line('service',1)
        self.assertTrue(Order([svc],service={id(svc):1}).signed())
    def test_only_service_partial(self):
        svc=line('service',0.4)
        self.assertFalse(Order([svc],service={id(svc):0.4}).signed())
    def test_two_services_one_pending(self):
        s1=line('service',1);s2=line('service',0)
        self.assertFalse(Order([s1,s2],service={id(s1):1}).signed())
    def test_only_good_complete_signed(self):
        g=line('consu',1)
        self.assertTrue(Order([g],[picking(g)]).signed())
    def test_only_good_no_signature(self):
        g=line('consu',1)
        self.assertFalse(Order([g],[picking(g,signed=False)]).signed())
    def test_only_good_pending_second(self):
        g1=line('consu',1);g2=line('consu',0)
        self.assertFalse(Order([g1,g2],[picking(g1)]).signed())
    def test_only_good_assigned_not_done(self):
        g=line('consu',1)
        self.assertFalse(Order([g],[picking(g,done=False)]).signed())
    def test_mixed_service_received_goods_pending(self):
        s=line('service',1);g=line('consu',0)
        self.assertFalse(Order([s,g],service={id(s):1}).signed())
    def test_mixed_goods_received_service_pending(self):
        s=line('service',0);g=line('consu',1)
        self.assertFalse(Order([s,g],[picking(g)]).signed())
    def test_mixed_all_signed_service_first(self):
        s=line('service',1);g=line('consu',1)
        self.assertTrue(Order([s,g],[picking(g)],{id(s):1}).signed())
    def test_mixed_all_signed_goods_first(self):
        s=line('service',1);g=line('consu',1)
        self.assertTrue(Order([g,s],[picking(g)],{id(s):1}).signed())
    def test_returned_goods_not_enough(self):
        s=line('service',1);g=line('consu',0.5)
        self.assertFalse(Order([s,g],[picking(g)],{id(s):1}).signed())
    def test_returned_service_not_enough(self):
        s=line('service',1);g=line('consu',1)
        self.assertFalse(Order([s,g],[picking(g)],{id(s):0.5}).signed())
    def test_no_items_not_signed(self):
        self.assertFalse(Order([]).signed())
    def test_only_downpayment_not_signed(self):
        self.assertFalse(Order([line('service',1,downpayment=True)]).signed())
    def test_ignored_note(self):
        s=line('service',1);n=line('service',1,display_type='line_note')
        self.assertTrue(Order([s,n],service={id(s):1}).signed())
    def test_scope_only_goods(self):
        self.assertEqual(Order([line('consu',1)]).scope(),'bienes')
    def test_scope_only_services(self):
        self.assertEqual(Order([line('service',1)]).scope(),'servicios')
    def test_scope_mixed(self):
        self.assertEqual(Order([line('service',1),line('consu',1)]).scope(),'bienes y servicios')
    def test_ux_no_extra_status_column(self):
        txt=(base/'models/cun_central_receipt_signature.py').read_text(encoding='utf-8')
        self.assertIn("'<th>Recibido CUN</th><th>Pendiente</th></tr></thead><tbody>'",txt)
        self.assertNotIn("'<th>Pendiente</th><th>Estado</th>",txt)
        self.assertNotIn("status = 'Recibido completo'",txt)

if __name__=='__main__':unittest.main(verbosity=2)
