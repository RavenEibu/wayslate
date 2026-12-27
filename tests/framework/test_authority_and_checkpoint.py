"""Standalone authority workspace and response checkpoint regression suite (no provider access)."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from authority_workspace import plan, select_executor, seat_pointers, RoutingError
from response_checkpoint import (Resource, Snapshot, TaskBinding, ResponseFinalizer,
                                 ResponseWork, execute_task_response, CheckpointError)


class FakeStore:
    def __init__(self):
        self.main = Resource('work', 'accepted', 'projects/demo/tasks/CASE-7.md')
        self.work = Resource('work', 'operator-a', 'projects/demo/tasks/CASE-7.md')
        self.seat = Resource('seat', 'operator-a', 'seat/current.json')
        self.docs = {self.main: Snapshot(self.main, 'a'*40, b'accepted'),
                     self.work: Snapshot(self.work, 'b'*40, b'proposal'),
                     self.seat: Snapshot(self.seat, 'c'*40, b'agenda')}
        self.writes = 0; self.allow = True; self.tamper = False
        self.denied = set(); self.fail_after_write = False
    def binding(self):
        return TaskBinding('CASE-7', 'operator-a', self.main, self.work, self.seat)
    def authenticate(self, binding):
        return binding.operator == 'operator-a' and binding.accepted == self.main and binding.working == self.work and binding.seat in (self.seat, None)
    def read(self, resource): return self.docs[resource]
    def authorize(self, resource, operator, operation_id):
        return self.allow and resource.authority not in self.denied and operator == 'operator-a' and resource != self.main
    def write_cas(self, snapshot, content, operation_id, operator):
        if self.docs[snapshot.resource] != snapshot: raise RuntimeError('CAS')
        self.writes += 1
        revision = f'{self.writes+1000:040x}'
        self.docs[snapshot.resource] = replace(snapshot, revision=revision, content=content)
        if self.fail_after_write: raise OSError('lost acknowledgment')
        return revision
    def read_at(self, resource, revision):
        if self.tamper: return b'tampered'
        current = self.docs[resource]
        return current.content if current.revision == revision else b''


class RoutingTests(unittest.TestCase):
    def test_lazy_reads(self):
        r = plan('read', 'work')
        self.assertEqual(['work'], r['dependencies'])
        self.assertFalse(r['private_checkpoint'])
        self.assertFalse(r['write'])
    def test_scoped_gates(self):
        self.assertIn('CAS_VERSION', plan('update', 'seat')['required_controls'])
        self.assertIn('HUMAN_GATE', plan('accept', 'work')['required_controls'])
        self.assertIn('TARGET_SCOPED_RUNTIME_GRANT', plan('execute', 'runtime')['required_controls'])
        self.assertNotIn('HUMAN_GATE', plan('propose', 'work')['required_controls'])
    def test_disallowed_operations(self):
        for e, a in [('execute', 'work'), ('update', 'framework'), ('read', 'runtime'), ('execute', 'seat')]:
            with self.subTest(e=e, a=a), self.assertRaises(RoutingError): plan(e, a)
    def test_operator_selects_roles(self):
        candidates = [{'id':'worker-1','qualified':True,'available':True,'authorized':True,'capabilities':['analysis']},
                      {'id':'worker-2','qualified':True,'available':True,'authorized':True,'capabilities':['analysis']}]
        prefs = {'roles':{'review':['worker-2','worker-1']},
                 'required_capabilities':{'review':['analysis']}, 'fallback':'automatic'}
        self.assertEqual('worker-2', select_executor('review', candidates, prefs)['executor'])
        candidates[1]['available'] = False
        self.assertEqual('worker-1', select_executor('review', candidates, prefs)['executor'])
    def test_fallback_and_unqualified(self):
        c=[{'id':'other','qualified':True,'available':True,'authorized':True,'capabilities':[]}]
        self.assertEqual('CONFIRMATION_REQUIRED', select_executor('review',c,{'roles':{'review':['preferred']}, 'fallback':'confirm'})['status'])
        c[0]['qualified'] = False
        self.assertEqual('NO_ELIGIBLE_PREFERRED', select_executor('review',c,{'fallback':'automatic'})['status'])
    def test_malformed(self):
        for prefs in [{'fallback':[]}, {'roles':[]}, {'required_capabilities':[]}, {'roles':{'r':[['x']]}}, {'unexpected':'x'}]:
            with self.subTest(prefs=prefs), self.assertRaises(RoutingError): select_executor('review',[],prefs)
    def test_capability_only_fallback_without_named_agent(self):
        options=[{'id':'candidate','qualified':True,'available':True,'authorized':True,'capabilities':['inspect']}]
        prefs={'required_capabilities':{'review':['inspect']},'fallback':'automatic'}
        self.assertEqual('candidate', select_executor('review',options,prefs)['executor'])
    def test_seat_projection(self):
        seat={'seat_id':'worker','state_version':1,'active_topics':[{'task':'CASE-7',
              'work_context_ref':'projects/demo/tasks/CASE-7.md','objective':'must not be copied'}],
              'environment_refs':[],'next_action':'must not be copied'}
        v=seat_pointers(seat)
        self.assertNotIn('objective',str(v)); self.assertNotIn('next_action',str(v))
        self.assertEqual('CASE-7',v['active_work'][0]['task'])


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.store=FakeStore();self.binding=self.store.binding();self.finalizer=ResponseFinalizer(self.store)
        self.session=self.finalizer.begin(self.binding)
    def finalize(self,events,**kwargs):
        return self.finalizer.close(self.session, operation_id='operation-001',events=events,**kwargs)
    def test_noop_no_private(self):
        self.assertEqual('TASK_CONTINUITY_UNCHANGED',self.finalize([])['status'])
        self.assertEqual(0,self.store.writes)
    def test_repeated_instruction_noop(self):
        self.assertEqual('TASK_CONTINUITY_UNCHANGED',self.finalize(['operator_instruction'],proposed_work=b'proposal')['status'])
    def test_work_write(self):
        d=self.finalize(['work','next_action'],proposed_work=b'changed')
        self.assertEqual('TASK_CHECKPOINT_PERSISTED',d['status'])
        self.assertEqual(1,self.store.writes)
        self.assertEqual(40,len(d['receipts'][0]['revision']))
        self.assertEqual(b'accepted',self.store.read(self.store.main).content)
    def test_denied_write(self):
        self.store.allow=False
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize(['work'],proposed_work=b'changed')['status'])
        self.assertEqual(0,self.store.writes)
    def test_missing_payload(self):
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize(['work'])['status'])
    def test_undeclared(self):
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize([],proposed_work=b'changed')['status'])
    def test_stale(self):
        self.store.docs[self.store.main] = replace(self.store.docs[self.store.main],revision='f'*40)
        self.assertEqual('TASK_CONTEXT_FRESHNESS_UNVERIFIED',self.finalize([])['status'])
    def test_private_only(self):
        session=self.finalizer.begin(self.binding,private_needed=True)
        d=self.finalizer.close(session,operation_id='operation-002',events=['selected_work'],proposed_seat=b'selected')
        self.assertEqual('TASK_CHECKPOINT_PERSISTED',d['status']);self.assertEqual(1,self.store.writes)
    def test_private_does_not_load_unneeded(self):
        binding=replace(self.binding,seat=None)
        session=self.finalizer.begin(binding)
        self.assertEqual('TASK_CONTINUITY_UNCHANGED',self.finalizer.close(session,operation_id='operation-003',events=[])['status'])
    def test_private_missing_blocks(self):
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize(['selected_work'],proposed_seat=b'selected')['status'])
    def test_wrong_operator(self):
        with self.assertRaises(CheckpointError):
            self.finalizer.begin(replace(self.binding,operator='operator-b'))
    def test_bad_readback(self):
        self.store.tamper=True
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize(['evidence'],proposed_work=b'changed')['status'])
    def test_ambiguous_write(self):
        self.store.fail_after_write=True
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',self.finalize(['work'],proposed_work=b'changed')['status'])
        self.store.fail_after_write=False
        fresh=self.finalizer.begin(self.binding)
        d=self.finalizer.close(fresh,operation_id='operation-004',events=['work'],proposed_work=b'changed')
        self.assertEqual('TASK_CONTINUITY_UNCHANGED',d['status']);self.assertEqual(1,self.store.writes)
    def test_partial_receipts(self):
        self.store.denied.add('seat')
        s=self.finalizer.begin(self.binding,private_needed=True)
        d=self.finalizer.close(s,operation_id='operation-005',events=['work','operator_preference'],proposed_work=b'changed',proposed_seat=b'selected')
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',d['status']);self.assertEqual(1,len(d['receipts']))
        self.assertEqual(['seat'],d['pending'])
    def test_wrapper_calls_finalizer(self):
        x=execute_task_response(store=self.store,binding=self.binding,operation_id='operation-006',
                                trusted_events=lambda:['work'],work=lambda _:ResponseWork('answer',proposed_work=b'changed'))
        self.assertEqual('TASK_CHECKPOINT_PERSISTED',x['checkpoint']['status'])
    def test_wrapper_does_not_publish_false_completion(self):
        self.store.allow=False
        x=execute_task_response(store=self.store,binding=self.binding,operation_id='operation-008',
                                trusted_events=lambda:['work'],work=lambda _:ResponseWork('Persisted!',proposed_work=b'changed'))
        self.assertIsNone(x['text']); self.assertEqual('TASK_CHECKPOINT_BLOCKED',x['checkpoint']['status'])
    def test_wrapper_invalid_collector(self):
        x=execute_task_response(store=self.store,binding=self.binding,operation_id='operation-007',
                                trusted_events=lambda: 1/0,work=lambda _:ResponseWork('answer'))
        self.assertEqual('TASK_CHECKPOINT_BLOCKED',x['checkpoint']['status'])

if __name__ == '__main__':unittest.main()
