"""Offline/dry-run guards. This module never claims Android device execution."""
from pathlib import Path
import os, sys, tempfile, unittest, xml.etree.ElementTree as ET
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault("ADB","nonexistent-adb-locator-unit-test")
os.environ.setdefault("ANDROID_SERIAL","emulator-locator-unit-test")
sys.path.insert(0,str(ROOT/"tests"))
import v028_device_flow as flow
sys.path[:0]=[str(ROOT/"assets"),str(ROOT.parent),str(ROOT.parent/"lite_engine")]
import mobile

def node(name,selected=False,kind="android.widget.ImageButton",text="",bounds="[0,0][160,48]"):
    return ET.Element("node",{"content-desc":name,"text":text,"class":kind,
        "enabled":"true","clickable":"true","selected":str(selected).lower(),"bounds":bounds})

def navtree(labels,active):
    root=ET.Element("hierarchy")
    for name in labels:root.append(node(name,name==active))
    return root

class DeviceContracts(unittest.TestCase):
    def test_icon_accessibility_requires_real_widget_and_selection(self):
        for system in (True,False):
            labels=flow.NAV if system else (flow.NAV[0],flow.NAV[2])
            for active in labels:
                with patch.object(flow,"state",return_value=navtree(labels,active)):
                    flow.nav_contract(system,active)
        invalid=navtree(flow.NAV,"剧情互动")
        invalid[0].set("text","剧情互动")
        with patch.object(flow,"state",return_value=invalid),self.assertRaises(AssertionError):
            flow.nav_contract(True)
        invalid=navtree(flow.NAV,"剧情互动")
        invalid[1].set("selected","true")
        with patch.object(flow,"state",return_value=invalid),self.assertRaises(AssertionError):
            flow.nav_contract(True)
        with patch.object(flow,"state",return_value=navtree(flow.NAV,"剧情互动")),self.assertRaises(AssertionError):
            flow.nav_contract(False)
    def test_accessible_row_retains_real_action_identity_and_risk(self):
        tree=ET.Element("hierarchy")
        for label in ("A，取水，执行","B，存入药草，需确认，执行","C，与许清商议，未选","D，收集药草×1，执行"):
            tree.append(node(label,kind="android.widget.LinearLayout"))
        self.assertEqual([flow.label(n) for n in flow.rows(tree,"执行")],["取水","收集药草×1"])
        self.assertEqual([flow.label(n) for n in flow.rows(tree,"未选")],["与许清商议"])
    def test_shop_exact_product_visible_enabled_hit_area(self):
        product="《百草识灵篇》";verb="兑换一份";tree=ET.Element("hierarchy")
        tree.append(node("",kind="android.widget.TextView",text=product,bounds="[32,737][340,751]"))
        self.assertIsNone(flow.visible_shop_action(tree,product,verb))
        tree.append(node(verb+"，别的商品",kind="android.widget.Button",text=verb,bounds="[350,100][450,144]"))
        self.assertIsNone(flow.visible_shop_action(tree,product,verb))
        exact=node(verb+"，"+product,kind="android.widget.Button",text=verb,bounds="[350,740][450,751]")
        tree.append(exact);self.assertIsNone(flow.visible_shop_action(tree,product,verb))
        exact.set("bounds","[350,200][450,244]");exact.set("enabled","false")
        self.assertIsNone(flow.visible_shop_action(tree,product,verb))
        exact.set("enabled","true")
        self.assertIs(flow.visible_shop_action(tree,product,verb),exact)
        self.assertIsNone(flow.visible_shop_action(tree,product,"研读"))
        panel=(ROOT/"app/src/com/lumen/textworld/WorldPanels.java").read_text()
        self.assertIn('if(buy||use)action.setContentDescription(action.getText()+"，"+label);',panel)
    def test_synthetic_real_ledger_matches_device_receipt_and_archive_contract(self):
        with tempfile.TemporaryDirectory() as root:
            def call(op,**kw):return mobile.handle(dict(op=op,root=root,**kw))
            p=call("preview",config=dict(family="东方仙侠",subgenre="宗门收徒",title="测试",system=True,character={'name':'顾南'},seed=42),source="离线测试")
            world=call("create",mode="ultra",token=p["token"])["id"]
            a=call("read",id=world)
            starter=next(x for x in a["system_cards"]["cards"] if x["id"]=="starter")
            self.assertEqual(starter["title"],"新手礼包")
            self.assertTrue(starter["available"])
            b=call("system",id=world,revision=a["revision"],request="test-v2-device-start",operation="claim",item="starter")
            receipt=[x for x in b["system_cards"]["events"] if x["kind"]=="receipt"][-1]
            self.assertEqual(receipt["title"],"已结算领取")
            self.assertEqual(receipt["delta"],{"food":2,"herbs":2,"tw_merit":2,"water":2})
            self.assertGreater(b["revision"],a["revision"])
            panels={x["id"]:x for x in b["panel"]["panels"]}
            for key in ("profile","inventory","organizations","status"):self.assertTrue(panels[key]["rows"])
            row=next(x for x in panels["status"]["rows"] if x["label"]=="世界时间")
            self.assertRegex(row["value"],r"第\d+日\s+\d\d:\d\d")
    def test_device_workflow_keeps_real_instrumentation_and_new_scoped_locators(self):
        ci=(ROOT/"ci/android-smoke.sh").read_text()
        for path in ("v028_device_flow.py","v027_shelf_device_flow.py","v029_native_transfer_device_flow.py","v029_portable_device_flow.py","runtime_upgrade_device.sh","ci_device.sh","run_v031_gift_device.sh","SceneMenuTest","ArchiveSectionsTest"):
            self.assertIn(path,ci)
        for f in ("V033AdvisorRuleInstrumentation","V033DiscipleInstrumentation"):
            self.assertIn('click("世界设定",false);click("按原话提出规则",true);',(ROOT/"tests/keystore"/(f+".java")).read_text())
        org=(ROOT/"tests/keystore/V034OrganizationInstrumentation.java").read_text()
        self.assertIn('click("人物与世界档案",false)',org)
        self.assertIn('click("组织",false)',org)
        self.assertIn('click("返回剧情",false);see("原档待选',org)
        self.assertNotIn('click("原档组织映射",true);see',org.split('click("组织",false);')[0])

if __name__=="__main__":unittest.main()
