"""Offline source contract checks; dynamic trust is exercised by real DTO/JVM tests separately."""
import re,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def src(n):return (ROOT/'app/src/com/lumen/textworld'/n).read_text('utf-8')
class OrgUIContract(unittest.TestCase):
    def setUp(self):self.flow=src('OrganizationMigrationFlow.java');self.protocol=src('OrganizationMigrationProtocol.java')
    def test_only_self_preselected(self):
        self.assertIn('selected.add("a")',self.protocol);self.assertIn('check.setChecked(s.contains(m.actor))',self.flow)
        self.assertIn('check.setEnabled(!owner)',self.flow);self.assertNotIn('全选',self.flow)
    def test_historical_never_checkbox(self):
        part=self.flow[self.flow.index('private void historical'):self.flow.index('private void readOnly')]
        self.assertIn('原档已故 · 仅历史人物（不可选择）',part);self.assertNotIn('CheckBox',part);self.assertNotIn('s.choose',part)
        self.assertIn('if(!organization.members.containsKey(id)',self.protocol)
    def test_two_consent_steps_offline(self):
        for word in ('核对明确具名名单','确认登记原有组织','返回修改明确名单'):self.assertIn(word,self.flow)
        for word in ('organization_import_inspect','organization_import_preview','organization_import_confirm'):self.assertIn(word,self.flow+self.protocol)
        self.assertNotRegex(self.flow+self.protocol,r'\.online\(|"key"\s*,|"online"\s*,\s*true|DeepSeek')
        self.assertIn('pv.authorize(a.view,a.current,request)',self.flow)
    def test_actual_response_required(self):
        self.assertIn('OrganizationMigrationProtocol.confirmed(r,pv,request)',self.flow)
        self.assertIn('organization_migration_committed',self.protocol);self.assertIn('candidate_sha256',self.protocol);self.assertIn('source_digest',self.protocol)
        self.assertIn('reward_issued',self.protocol);self.assertIn('new_join_count',self.protocol)
        self.assertIn('不自动重试',self.flow)
    def test_no_history_or_asset_reconstruction(self):
        for word in ('原档金库未知（不等于零）','不形成亲传绑定','不发放奖励','不是当前具名名单'):self.assertIn(word,self.flow+self.protocol)
        self.assertIn('chapter_source',self.protocol);self.assertIn('disciple_bindings',self.protocol);self.assertIn('unknown_archive_no_native_assets_transferred',self.protocol)
    def test_integrated_entries(self):
        self.assertIn('OrganizationMigrationFlow.supported(a.view)',src('WorldPanels.java'))
        self.assertIn('OrganizationMigrationFlow.open(a',src('WorldPanels.java'))
        self.assertNotIn('OrganizationMigrationFlow.open(a',src('StoryFlow.java'))
        self.assertIn('organization_migration',src('StoryFlow.java'))
        self.assertIn('own_role_text',src('WorldPanels.java'))
if __name__=='__main__':unittest.main()
