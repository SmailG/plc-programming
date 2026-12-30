"""Format checkers: each valid sample is clean, each targeted breakage is caught.

Valid samples follow the skeletons of real exports (Beremiz PLCopen XML, TIA V18
SimaticML, TwinCAT 4026 .TcPOU, Rockwell v36 L5X, Control Expert V15 XEF, 4diac .fbt).
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import plc_validate  # noqa: E402
from linear_support import cpu_clock  # noqa: E402
from plccheck.st import lint_st  # noqa: E402
from plccheck.xmlutil import XmlError, parse_bytes, sniff_root  # noqa: E402

TC6_NS = "http://www.plcopen.org/xml/tc6_0201"
PLCOPEN = """<?xml version="1.0" encoding="utf-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201" xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <fileHeader companyName="c" productName="p" productVersion="1" creationDateTime="2026-09-27T12:00:00"/>
  <contentHeader name="demo">
    <coordinateInfo><fbd><scaling x="1" y="1"/></fbd><ld><scaling x="1" y="1"/></ld><sfc><scaling x="1" y="1"/></sfc></coordinateInfo>
  </contentHeader>
  <types>
    <dataTypes/>
    <pous>
      <pou name="CounterST" pouType="functionBlock">
        <interface>
          <inputVars><variable name="Reset"><type><BOOL/></type></variable></inputVars>
          <localVars>
            <variable name="Cnt"><type><INT/></type></variable>
            <variable name="tDelay"><type><derived name="TON"/></type></variable>
          </localVars>
        </interface>
        <body>
          <ST>
            <xhtml:p><![CDATA[tDelay(IN := NOT Reset, PT := T#1S);
IF Reset THEN
  Cnt := 0;
ELSIF tDelay.Q THEN
  Cnt := Cnt + 1;
END_IF;]]></xhtml:p>
          </ST>
        </body>
      </pou>
      <pou name="Rung" pouType="program">
        <body>
          <LD>
            <leftPowerRail localId="1"><position x="10" y="10"/><connectionPointOut formalParameter=""/></leftPowerRail>
            <contact localId="2" edge="rising"><position x="60" y="20"/>
              <connectionPointIn><connection refLocalId="1"/></connectionPointIn><connectionPointOut/><variable>Start</variable></contact>
            <coil localId="3" storage="set"><position x="140" y="20"/>
              <connectionPointIn><connection refLocalId="2"/></connectionPointIn><connectionPointOut/><variable>Motor</variable></coil>
            <rightPowerRail localId="4"><position x="220" y="10"/>
              <connectionPointIn><connection refLocalId="3"/></connectionPointIn></rightPowerRail>
          </LD>
        </body>
      </pou>
    </pous>
  </types>
  <instances><configurations/></instances>
</project>
"""

SIMATICML = """<?xml version="1.0" encoding="utf-8"?>
<Document>
  <Engineering version="V18" />
  <SW.Blocks.FC ID="0">
    <AttributeList>
      <Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v5">
        <Section Name="Input"><Member Name="In1" Datatype="Bool" /></Section>
        <Section Name="Output" />
        <Section Name="InOut" />
        <Section Name="Temp" />
        <Section Name="Constant" />
        <Section Name="Return"><Member Name="Ret_Val" Datatype="Void" /></Section>
      </Sections></Interface>
      <MemoryLayout>Optimized</MemoryLayout>
      <Name>FC_Demo</Name>
      <Number>1</Number>
      <ProgrammingLanguage>LAD</ProgrammingLanguage>
    </AttributeList>
    <ObjectList>
      <SW.Blocks.CompileUnit ID="3" CompositionName="CompileUnits">
        <AttributeList>
          <NetworkSource><FlgNet xmlns="http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4">
            <Parts>
              <Access Scope="LocalVariable" UId="21"><Symbol><Component Name="In1" /></Symbol></Access>
              <Part Name="Coil" UId="22" />
            </Parts>
            <Wires>
              <Wire UId="23"><IdentCon UId="21" /><NameCon UId="22" Name="operand" /></Wire>
            </Wires>
          </FlgNet></NetworkSource>
          <ProgrammingLanguage>LAD</ProgrammingLanguage>
        </AttributeList>
      </SW.Blocks.CompileUnit>
    </ObjectList>
  </SW.Blocks.FC>
</Document>
"""

TCPOU = """<?xml version="1.0" encoding="utf-8"?>
<TcPlcObject Version="1.1.0.1" ProductVersion="3.1.4026.12">
  <POU Name="FB_Demo" Id="{516536b5-0000-4000-8000-000000000001}" SpecialFunc="None">
    <Declaration><![CDATA[FUNCTION_BLOCK FB_Demo
VAR
    tonWait : TON;
    bGo     : BOOL;
END_VAR
]]></Declaration>
    <Implementation>
      <ST><![CDATA[tonWait(IN := bGo, PT := T#2S);]]></ST>
    </Implementation>
    <Method Name="Reset" Id="{a81886a0-0000-4000-8000-000000000002}">
      <Declaration><![CDATA[METHOD Reset : BOOL
]]></Declaration>
      <Implementation><ST><![CDATA[bGo := FALSE;
Reset := TRUE;]]></ST></Implementation>
    </Method>
  </POU>
</TcPlcObject>
"""

L5X = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<RSLogix5000Content SchemaRevision="1.0" SoftwareRevision="36.00" TargetName="Demo" TargetType="Controller" ContainsContext="false">
<Controller Use="Target" Name="Demo" ProcessorType="1756-L85E">
  <Tags><Tag Name="Start" TagType="Base" DataType="BOOL"/><Tag Name="T1" TagType="Base" DataType="TIMER"/></Tags>
  <Programs><Program Name="Main"><Routines>
    <Routine Name="R01" Type="RLL"><RLLContent>
      <Rung Number="0" Type="N"><Text><![CDATA[XIC(Start)[,XIC(Run) ]XIO(Stop)OTE(Run);]]></Text></Rung>
      <Rung Number="1" Type="N"><Text><![CDATA[XIC(Run)TON(T1,5000,0);]]></Text></Rung>
    </RLLContent></Routine>
    <Routine Name="R02" Type="ST"><STContent>
      <Line Number="0"><![CDATA[IF Run THEN]]></Line>
      <Line Number="1"><![CDATA[  Count := Count + 1;]]></Line>
      <Line Number="2"><![CDATA[END_IF;]]></Line>
    </STContent></Routine>
  </Routines></Program></Programs>
</Controller>
</RSLogix5000Content>
"""

XEF = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<FEFExchangeFile>
  <fileHeader company="Schneider Automation" product="Control Expert V15.0" dateTime="date_and_time#2021-4-1-17:47:9" content="Fichier source projet" DTDVersion="41"></fileHeader>
  <contentHeader name="Projet" version="1.1.11"></contentHeader>
  <FBSource nameOfFBType="DFB_Pump" version="0.06">
    <inputParameters><variables name="IN1" typeName="BOOL"/></inputParameters>
    <FBProgram name="Main"><STSource>OUT1 := IN1;</STSource></FBProgram>
  </FBSource>
  <dataBlock>
    <variables name="Pump1" typeName="DFB_Pump"/>
    <variables name="Level" typeName="INT" topologicalAddress="%MW100"/>
  </dataBlock>
  <program>
    <identProgram name="Progr1" type="section" task="MAST" SectionOrder="1"></identProgram>
    <STSource>Pump1 (IN1 := TRUE);</STSource>
  </program>
</FEFExchangeFile>
"""

FBT = """<?xml version="1.0" encoding="UTF-8"?>
<FBType Name="E_Toggle" Comment="demo">
  <Identification Standard="61499-2"/>
  <InterfaceList>
    <EventInputs><Event Name="REQ" Type="Event"><With Var="IN"/></Event></EventInputs>
    <EventOutputs><Event Name="CNF" Type="Event"><With Var="OUT"/></Event></EventOutputs>
    <InputVars><VarDeclaration Name="IN" Type="BOOL"/></InputVars>
    <OutputVars><VarDeclaration Name="OUT" Type="BOOL"/></OutputVars>
  </InterfaceList>
  <BasicFB>
    <ECC>
      <ECState Name="START" x="0" y="0"/>
      <ECState Name="RUN" x="0" y="0"><ECAction Algorithm="Toggle" Output="CNF"/></ECState>
      <ECTransition Source="START" Destination="RUN" Condition="REQ" x="0" y="0"/>
      <ECTransition Source="RUN" Destination="START" Condition="1" x="0" y="0"/>
    </ECC>
    <Algorithm Name="Toggle"><ST Text="OUT := NOT IN;"/></Algorithm>
  </BasicFB>
</FBType>
"""

AML = """<?xml version="1.0" encoding="utf-8"?>
<CAEXFile xmlns="http://www.dke.de/CAEX" SchemaVersion="3.0" FileName="plant.aml">
  <SuperiorStandardVersion>AutomationML 2.10</SuperiorStandardVersion>
  <SourceDocumentInformation OriginName="t" OriginID="t" OriginVersion="1.0" LastWritingDateTime="2026-09-27T12:00:00Z"/>
  <InstanceHierarchy Name="Plant">
    <InternalElement Name="PLC_Program" ID="e1">
      <ExternalInterface Name="MainPOU" ID="i1" RefBaseClassPath="AMLBase@AutomationMLInterfaceClassLib/AutomationMLBaseInterface/ExternalDataConnector/PLCopenXMLInterface">
        <Attribute Name="refURI" AttributeDataType="xs:anyURI"><Value>file:///plc.xml#Main</Value></Attribute>
      </ExternalInterface>
    </InternalElement>
  </InstanceHierarchy>
</CAEXFile>
"""

DEXPI = """<?xml version="1.0" encoding="utf-8"?>
<PlantModel>
  <PlantInformation Application="Dexpi" ApplicationVersion="1.3" SchemaVersion="4.1" Discipline="PID" Is3D="no"><UnitsOfMeasure/></PlantInformation>
  <Equipment ID="pump1" ComponentClass="Pump"/>
  <ProcessInstrumentationFunction ID="pif1" ComponentClass="ProcessInstrumentationFunction">
    <Association Type="is located in" ItemID="pump1"/>
  </ProcessInstrumentationFunction>
</PlantModel>
"""


def run(files: dict[str, str]):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, content in files.items():
            p = Path(d) / name
            p.write_text(content, encoding="utf-8")
            paths.append(p)
        results = {p.name: plc_validate.check_file(p, None) for p in paths}
    return results


def codes(files: dict[str, str], name: str | None = None):
    res = run(files)
    name = name or next(iter(files))
    fmt, findings = res[name]
    return fmt, sorted(f.code for f in findings)


class DetectionAndValidSamples(unittest.TestCase):
    def test_valid_samples_are_clean(self):
        samples = {
            "a.xml": (PLCOPEN, "plcopen"), "FC_Demo.xml": (SIMATICML, "simaticml"),
            "FB_Demo.TcPOU": (TCPOU, "twincat"), "demo.L5X": (L5X, "l5x"),
            "demo.xef": (XEF, "control-expert"), "E_Toggle.fbt": (FBT, "iec61499"),
            "dexpi.xml": (DEXPI, "dexpi"),
        }
        for name, (content, fmt) in samples.items():
            with self.subTest(name=name):
                self.assertEqual(codes({name: content}), (fmt, []))

    def test_aml_link_resolves(self):
        plc = PLCOPEN.replace('<pou name="CounterST"', '<pou name="CounterST" globalId="Main"')
        res = run({"plant.aml": AML, "plc.xml": plc})
        self.assertEqual(res["plant.aml"], ("aml", []))

    def test_unrelated_xml_is_ignored(self):
        self.assertEqual(codes({"pom.xml": '<project xmlns="http://maven.apache.org/POM/4.0.0"/>'}), (None, []))


class PLCopenBreakage(unittest.TestCase):
    def test_duplicate_local_id_and_dangling_connection(self):
        bad = PLCOPEN.replace('<coil localId="3"', '<coil localId="2"').replace('refLocalId="3"', 'refLocalId="9"')
        self.assertEqual(codes({"a.xml": bad})[1], ["PX020", "PX021"])

    def test_missing_coordinate_info(self):
        bad = PLCOPEN.replace("<sfc><scaling x=\"1\" y=\"1\"/></sfc>", "")
        self.assertEqual(codes({"a.xml": bad})[1], ["PX004"])

    def test_st_body_errors_are_reported_with_file_line(self):
        bad = PLCOPEN.replace("END_IF;]]>", "]]>")
        res = run({"a.xml": bad})["a.xml"][1]
        self.assertEqual([f.code for f in res], ["ST002"])
        self.assertEqual(res[0].line, 21)  # the IF line in the file, not in the CDATA

    def test_conditional_timer_in_st_body(self):
        bad = PLCOPEN.replace("tDelay(IN := NOT Reset, PT := T#1S);\nIF Reset THEN",
                              "IF Reset THEN\n  tDelay(IN := TRUE, PT := T#1S);")
        self.assertEqual(codes({"a.xml": bad})[1], ["ST030"])

    def test_sfc_rules(self):
        sfc = PLCOPEN.replace("<LD>", "<SFC>").replace("</LD>", """
            <step localId="10" name="Init" initialStep="true"/>
            <step localId="11" name="Fill" initialStep="true"/>
            <actionBlock localId="12"><action localId="13" qualifier="L"><reference name="Open"/></action>
              <action localId="14" qualifier="X"><reference name="Other"/></action></actionBlock>
          </SFC>""")
        self.assertEqual(codes({"a.xml": sfc})[1], ["PX030", "PX031", "PX032"])

    def test_vendor_addData_only(self):
        vendor = PLCOPEN.replace(PLCOPEN[PLCOPEN.index("<pous>"):PLCOPEN.index("</pous>") + 7], "<pous/>").replace(
            "<instances>", '<addData><data name="http://www.3s-software.com/plcopenxml/pou" handleUnknown="implementation"/></addData><instances>')
        self.assertIn("PX050", codes({"a.xml": vendor})[1])


class SimaticBreakage(unittest.TestCase):
    def test_namespace_version_mismatch(self):
        bad = SIMATICML.replace("FlgNet/v4", "FlgNet/v5")
        self.assertEqual(codes({"b.xml": bad})[1], ["SM003"])

    def test_dangling_wire_and_duplicate_uid(self):
        bad = SIMATICML.replace('<IdentCon UId="21" />', '<IdentCon UId="99" />').replace('<Part Name="Coil" UId="22" />', '<Part Name="Coil" UId="21" />')
        self.assertEqual(codes({"b.xml": bad})[1], ["SM020", "SM021", "SM021"])

    def test_invalid_section_and_missing_return(self):
        bad = SIMATICML.replace('<Section Name="Return"><Member Name="Ret_Val" Datatype="Void" /></Section>', '<Section Name="Static" />')
        self.assertEqual(codes({"b.xml": bad})[1], ["SM013", "SM013"])

    def test_simatic_sd_balance(self):
        good = '{ S7_Language := "LAD" }\nNETWORK\n    RUNG wire#powerrail\n        Coil( #Out )\n    END_RUNG\nEND_NETWORK\n'
        self.assertEqual(codes({"x.s7dcl": good}), ("simatic-sd", []))
        self.assertEqual(codes({"x.s7dcl": good.replace("    END_RUNG\n", "")})[1], ["SD001"])


class TwinCatBreakage(unittest.TestCase):
    def test_name_mismatch_and_file_name(self):
        bad = TCPOU.replace("FUNCTION_BLOCK FB_Demo", "FUNCTION_BLOCK FB_Other")
        self.assertEqual(codes({"FB_Demo.TcPOU": bad})[1], ["TC011"])
        self.assertEqual(codes({"Wrong.TcPOU": TCPOU})[1], ["TC012"])

    def test_duplicate_id(self):
        bad = TCPOU.replace("{a81886a0-0000-4000-8000-000000000002}", "{516536b5-0000-4000-8000-000000000001}")
        self.assertEqual(codes({"FB_Demo.TcPOU": bad})[1], ["TC005"])

    def test_timer_called_only_in_method_conditionally(self):
        bad = TCPOU.replace("tonWait(IN := bGo, PT := T#2S);", "").replace(
            "bGo := FALSE;", "IF bGo THEN tonWait(IN := TRUE, PT := T#2S); END_IF;")
        self.assertEqual(codes({"FB_Demo.TcPOU": bad})[1], ["ST030"])


class LogixBreakage(unittest.TestCase):
    def test_rung_errors_and_double_coil(self):
        bad = L5X.replace("OTE(Run);]]>", "OTE(Run)]]>").replace("TON(T1,5000,0);", "TON(T1,5000);OTE(Run);")
        self.assertEqual(codes({"d.L5X": bad})[1], ["LX020", "LX022", "LX040"])

    def test_duplicate_tag(self):
        bad = L5X.replace('<Tag Name="T1"', '<Tag Name="Start"')
        self.assertEqual(codes({"d.L5X": bad})[1], ["LX011"])

    def test_l5k_balance(self):
        good = "CONTROLLER Demo (ProcessorType := \"1756-L85E\")\n\tPROGRAM Main\n\t\tROUTINE R01\n\t\t\tN: XIC(a)OTE(b);\n\t\tEND_ROUTINE\n\tEND_PROGRAM\nEND_CONTROLLER\n"
        self.assertEqual(codes({"d.L5K": good}), ("l5k", []))
        self.assertEqual(codes({"d.L5K": good.replace("\t\tEND_ROUTINE\n", "")})[1], ["LX050"])


L5K_RM014D = """CONTROLLER example_controller (Description := "controller description",
    ProcessorType := "1756-L73", Major := 22, TimeSlice := 20)
  MODULE Local (Parent := "Local", CatalogNumber := "1756-L73") END_MODULE
  TAG
  END_TAG
  PROGRAM MainProgram (MAIN := "MainRoutine", MODE := 0, DisableFlag := 0)
    TAG
    END_TAG
    ROUTINE MainRoutine
      RC: "This is a rung comment for the first rung.";
      N: XIC(input1)XIC(input2)OTE(output1)OTE(output2);
    END_ROUTINE
    ST_ROUTINE Calc
      'IF input1 THEN
      '  count := count + 1;
      'END_IF;
    END_ST_ROUTINE
  END_PROGRAM
  TASK MainTask (Type := CONTINUOUS, Rate := 10, Priority := 10, Watchdog := 500)
    MainProgram;
  END_TASK
  CONFIG CST(SystemTimeMasterID := 0) END_CONFIG
END_CONTROLLER
"""

E_SR_4DIAC = """<?xml version="1.0" encoding="UTF-8"?>
<FBType Name="E_SR" Comment="Event-driven bistable">
  <Identification Standard="61499-1 Annex A"/>
  <VersionInfo Version="3.0" Author="x" Date="2025-04-14"/>
  <InterfaceList>
    <EventInputs><Event Name="S" Type="Event"/><Event Name="R" Type="Event"/></EventInputs>
    <EventOutputs><Event Name="EO" Type="Event"><With Var="Q"/></Event></EventOutputs>
    <OutputVars><VarDeclaration Name="Q" Type="BOOL"/></OutputVars>
  </InterfaceList>
  <BasicFB>
    <ECC>
      <ECState Name="START"/>
      <ECState Name="SET"><ECAction Algorithm="SET" Output="EO"/></ECState>
      <ECState Name="RESET"><ECAction Algorithm="RESET" Output="EO"/></ECState>
      <ECTransition Source="START" Destination="SET" Condition="S"/>
      <ECTransition Source="SET" Destination="RESET" Condition="R"/>
      <ECTransition Source="RESET" Destination="SET" Condition="S"/>
    </ECC>
    <Algorithm Name="SET"><ST><![CDATA[Q := TRUE;]]></ST></Algorithm>
    <Algorithm Name="RESET"><ST><![CDATA[Q := FALSE;]]></ST></Algorithm>
  </BasicFB>
</FBType>
"""

E_TRAIN_LIKE = """<?xml version="1.0" encoding="UTF-8"?>
<FBType Name="E_TRAIN_LIKE">
  <InterfaceList>
    <EventInputs><Event Name="START" Type="Event"><With Var="N"/></Event></EventInputs>
    <EventOutputs><Event Name="EO" Type="Event"/></EventOutputs>
    <InputVars><VarDeclaration Name="N" Type="UINT"/></InputVars>
    <Plugs><AdapterDeclaration Name="TMR" Type="ATimeOut"/></Plugs>
  </InterfaceList>
  <FBNetwork>
    <FB Name="CTR" Type="iec61499::events::E_CTU"/>
    <EventConnections>
      <Connection Source="START" Destination="CTR.R"/>
      <Connection Source="TMR.TimeOut" Destination="EO"/>
    </EventConnections>
    <DataConnections><Connection Source="N" Destination="CTR.PV"/></DataConnections>
  </FBNetwork>
</FBType>
"""


class GroundedSamples(unittest.TestCase):
    def test_rm014d_l5k_example_is_clean(self):
        self.assertEqual(codes({"x.L5K": L5K_RM014D}), ("l5k", []))

    def test_l5k_st_routine_is_linted(self):
        bad = L5K_RM014D.replace("      'END_IF;\n", "")
        self.assertEqual(codes({"x.L5K": bad})[1], ["ST002"])

    def test_4diac_cdata_algorithm(self):
        self.assertEqual(codes({"E_SR.fbt": E_SR_4DIAC}), ("iec61499", []))
        bad = E_SR_4DIAC.replace("Q := TRUE;", "Q = TRUE;")
        self.assertEqual(codes({"E_SR.fbt": bad})[1], ["ST010"])

    def test_composite_with_adapter_plug(self):
        self.assertEqual(codes({"E_T.fbt": E_TRAIN_LIKE}), ("iec61499", []))
        bad = E_TRAIN_LIKE.replace('Destination="CTR.PV"', 'Destination="CTX.PV"')
        self.assertEqual(codes({"E_T.fbt": bad})[1], ["FB020"])

    def test_logix_v36_mnemonics(self):
        v36 = L5X.replace("TON(T1,5000,0);", "GT(Count,10)MOVE(1,Flag)LIMIT(0,Count,9)TON(T1,?,?);")
        self.assertEqual(codes({"d.L5X": v36}), ("l5x", []))
        bad = L5X.replace("TON(T1,5000,0);", "GT(Count)MOVE(1,Flag,X);")
        self.assertEqual(codes({"d.L5X": bad})[1], ["LX022", "LX022"])


class OtherBreakage(unittest.TestCase):
    def test_control_expert_duplicates_and_st(self):
        bad = XEF.replace('name="Level"', 'name="Pump1"').replace("Pump1 (IN1 := TRUE);", "IF x THEN y := 1;")
        self.assertEqual(codes({"e.xef": bad})[1], ["CX010", "ST002"])

    def test_iec61499_ecc(self):
        bad = FBT.replace('Algorithm="Toggle"', 'Algorithm="Nope"').replace('<With Var="IN"/>', '<With Var="X"/>').replace(
            'Source="RUN" Destination="START"', 'Source="RUN" Destination="GONE"')
        self.assertEqual(codes({"E_Toggle.fbt": bad})[1], ["FB005", "FB012", "FB014"])

    def test_aml_rules(self):
        bad = AML.replace('ID="i1"', 'ID="e1"').replace("<SourceDocumentInformation", "<X").replace("<Value>file:///plc.xml#Main</Value>", "<Value>file:///missing.xml</Value>")
        self.assertEqual(codes({"plant.aml": bad})[1], ["AM003", "AM004", "AM011"])

    def test_aml_link_to_a_directory_is_skipped_and_to_a_file_is_checked(self):
        # A target that exists but is not a regular file is never read.
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "docs").mkdir()
            (base / "plc.xml").write_text(PLCOPEN, encoding="utf-8")
            targets = {
                "relative directory": ("docs#Main", []),
                "absolute directory": (f"{base / 'docs'}#Main", []),
                "regular file": ("plc.xml#Main", ["AM012"]),
            }
            for name, (ref, expected) in targets.items():
                with self.subTest(target=name):
                    aml = base / "plant.aml"
                    aml.write_text(AML.replace("file:///plc.xml#Main", ref), encoding="utf-8")
                    fmt, findings = plc_validate.check_file(aml, None)
                    self.assertEqual((fmt, sorted(f.code for f in findings)), ("aml", expected))

    def test_dexpi_rules(self):
        bad = DEXPI.replace('ID="pif1"', 'ID="pump1"').replace('ItemID="pump1"', 'ItemID="nothing"')
        self.assertEqual(codes({"dexpi.xml": bad})[1], ["DX003", "DX004"])

    def test_csv(self):
        self.assertEqual(codes({"t.csv": "Name;Type\nA;BOOL\nB;INT\n"}), ("csv", []))
        self.assertEqual(codes({"t.csv": "Name;Type\nA;BOOL\nA;INT\n"})[1], ["CS004"])
        self.assertEqual(codes({"t.csv": "Name;Type\nA;BOOL\nB;INT;extra\nC;INT\n"})[1], ["CS002"])

    def test_broken_xml(self):
        self.assertEqual(codes({"x.TcPOU": "<TcPlcObject><POU></TcPlcObject>"})[1], ["XML001"])


class XmlEntityGuard(unittest.TestCase):
    """An entity declaration is refused; a bare DOCTYPE and plain text are not."""

    PLCOPEN_ENTITY = PLCOPEN.replace("<project", '<!DOCTYPE project [<!ENTITY x "y">]>\n<project', 1)
    ENTITY_DOC = '<?xml version="1.0"?>\n<!DOCTYPE x [\n<!ENTITY x "y">\n]>\n<x>&x;</x>\n'

    def refused(self, data: bytes) -> XmlError:
        with self.assertRaises(XmlError) as ctx:
            parse_bytes(data)
        return ctx.exception

    def test_entity_declaration_is_refused_with_its_line(self):
        exc = self.refused(self.ENTITY_DOC.encode())
        self.assertEqual(str(exc), "XML entity declarations are not supported")
        self.assertEqual(exc.line, 3)

    def test_utf16_entity_declaration_is_refused(self):
        exc = self.refused(self.ENTITY_DOC.replace('"1.0"?>', '"1.0" encoding="utf-16"?>').encode("utf-16"))
        self.assertEqual((str(exc), exc.line), ("XML entity declarations are not supported", 3))

    def test_every_declaration_kind_is_refused(self):
        kinds = {
            "internal": '<!ENTITY x "y">',
            "parameter": '<!ENTITY % p "y">',
            "external": '<!ENTITY x SYSTEM "file.txt">',
            "unparsed": '<!NOTATION n SYSTEM "n"><!ENTITY x SYSTEM "file.bin" NDATA n>',
        }
        for name, decl in kinds.items():
            with self.subTest(kind=name):
                exc = self.refused(f"<!DOCTYPE x [{decl}]><x/>".encode())
                self.assertEqual(str(exc), "XML entity declarations are not supported")

    def test_entity_declaration_is_an_xml001_finding_for_an_explicit_format(self):
        fmt, findings = plc_validate.check_file(self.write("a.xml", self.PLCOPEN_ENTITY), "plcopen")
        self.assertEqual((fmt, [(f.code, f.line) for f in findings]), ("plcopen", [("XML001", 2)]))

    def test_detect_skips_a_document_that_declares_an_entity(self):
        # The sniffer must not expand entities, so it gives up on the file; the edit-time hook
        # skips it like any non-PLC .xml.
        self.assertIsNone(plc_validate.detect(self.write("a.xml", self.PLCOPEN_ENTITY)))
        other = '<!DOCTYPE note [<!ENTITY x "y">]>\n<note a="&x;"/>\n'
        path = self.write("note.xml", other)
        self.assertEqual(plc_validate.check_file(path, None), (None, []))

    def test_sniff_root_does_not_expand_an_entity_used_in_a_root_attribute(self):
        doc = f'<!DOCTYPE project [<!ENTITY e "lol">]>\n<project xmlns="{TC6_NS}" a="&e;"/>'
        self.assertEqual(sniff_root(self.write("a.xml", doc)), ("", ""))

    def test_sniff_root_does_not_expand_an_entity_used_in_an_attlist_default(self):
        doc = f'<!DOCTYPE project [<!ENTITY e "lol"><!ATTLIST project a CDATA "&e;">]>\n<project xmlns="{TC6_NS}"/>'
        self.assertEqual(sniff_root(self.write("a.xml", doc)), ("", ""))

    def test_gbk_characters_in_a_file_that_declares_gb2312_keep_their_names_apart(self):
        doc = '<?xml version="1.0" encoding="gb2312"?><r a="\u4e17" b="\u4fb3"/>'
        node = parse_bytes(doc.encode("gbk"))
        self.assertEqual((node.attrib["a"], node.attrib["b"]), ("\u4e17", "\u4fb3"))

    def test_utf16_plcopen_with_an_entity_is_treated_like_a_utf8_one(self):
        doc = self.PLCOPEN_ENTITY.replace('encoding="utf-8"', 'encoding="utf-16"')
        path = self.write("a.xml", "")
        path.write_bytes(doc.encode("utf-16"))
        self.assertIsNone(plc_validate.detect(path))
        fmt, findings = plc_validate.check_file(path, "plcopen")
        self.assertEqual((fmt, [(f.code, f.line) for f in findings]), ("plcopen", [("XML001", 2)]))

    def test_entity_text_outside_a_declaration_is_not_refused(self):
        entity = '<!ENTITY x "y">'
        docs = {
            "comment": f'<!-- {entity} --><project xmlns="{TC6_NS}"/>',
            "comment in subset": f'<!DOCTYPE project [<!-- {entity} -->]><project xmlns="{TC6_NS}"/>',
            "processing instruction": f'<?pi {entity} ?><project xmlns="{TC6_NS}"/>',
            "cdata": f'<project xmlns="{TC6_NS}"><![CDATA[{entity}]]></project>',
            "element, attlist, notation": (
                '<!DOCTYPE project [<!ELEMENT project ANY><!ATTLIST project a CDATA "v">'
                f'<!NOTATION n SYSTEM "n">]><project xmlns="{TC6_NS}"/>'),
        }
        for name, doc in docs.items():
            with self.subTest(case=name):
                self.assertEqual(parse_bytes(doc.encode()).tag, "project")
                self.assertEqual(sniff_root(self.write("a.xml", doc)), (TC6_NS, "project"))

    def write(self, name: str, content: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_doctype_with_external_dtd_still_validates(self):
        dtd = '<!DOCTYPE FBType SYSTEM "http://www.holobloc.com/xml/LibraryElement.dtd">\n'
        fbdk = FBT.replace("<FBType", dtd + "<FBType", 1)
        self.assertEqual(codes({"E_Toggle.fbt": fbdk}), ("iec61499", []))
        self.assertEqual(parse_bytes(fbdk.encode()).tag, "FBType")

    def test_text_chunks_join_into_one_text_per_node(self):
        data = ("<r>" + "x&lt;" * 200 + "<c>in</c>tail&amp;<![CDATA[cd]]>\n<c/>end</r>").encode()
        root = parse_bytes(data)
        self.assertEqual(root.text, "x<" * 200 + "tail&cd\nend")
        self.assertEqual(root.text_line, 1)
        self.assertEqual([c.text for c in root.children], ["in", ""])

    def test_text_line_is_the_first_chunk_line(self):
        root = parse_bytes(b"<r>\n<a/>\nlate</r>")
        self.assertEqual((root.text, root.text_line), ("\n\nlate", 1))
        root = parse_bytes(b"<r><a/>\n\n<b>x</b></r>")
        self.assertEqual((root.text, root.text_line), ("\n\n", 1))


class XmlTextJoinScaling(unittest.TestCase):
    """Text split into many chunks (one per entity reference) must parse in linear time (CPU time)."""

    RUNS = 3
    SMALL, BIG = 40_000, 160_000  # BIG is 4x SMALL: linear work is about 4x, quadratic about 16x
    MAX_RATIO = 8
    TIMER_FLOOR = 0.01  # seconds; keeps the ratio meaningful if the small run is below timer noise

    def best_of_runs(self, n: int) -> float:
        data = (f'<project xmlns="{TC6_NS}"><a>' + "x&lt;" * n + "</a></project>").encode()
        best = float("inf")
        for _ in range(self.RUNS):
            start = cpu_clock()
            parse_bytes(data)
            best = min(best, cpu_clock() - start)
        return best

    def test_text_join_time_grows_linearly_with_the_chunk_count(self):
        # A ratio, not an absolute bound, so a slow CI runner does not flake: both sizes slow
        # down together. Process (CPU) time, not wall time: both are single-thread CPU-bound, and it
        # drops scheduler noise. Best of three drops a run that a hiccup inflated, which would
        # otherwise push the ratio up. Appending each chunk to node.text copies the text so far
        # each time (quadratic) and lands near 16x; one join per element lands near 4x.
        t_small, t_big = self.best_of_runs(self.SMALL), self.best_of_runs(self.BIG)
        self.assertLess(t_big, self.MAX_RATIO * max(t_small, self.TIMER_FLOOR),
                        f"{self.SMALL} chunks took {t_small:.3f}s, {self.BIG} chunks took {t_big:.3f}s")


class StNestingScaling(unittest.TestCase):
    """ST lint CPU time must grow linearly with the nesting depth: no rescan of the open blocks per token."""

    RUNS = 3
    SMALL, BIG = 2_000, 8_000  # BIG is 4x SMALL: linear work is about 4x, quadratic about 16x
    MAX_RATIO = 8
    TIMER_FLOOR = 0.01  # seconds; keeps the ratio meaningful if the small run is below timer noise

    # Each input leaves every block open, so the stack is n deep where a rescan would run. A scan for
    # a keyword stops at the first match, so the IF input only exposes the loop scan and the FOR input the
    # conditional scan.
    INPUTS = {
        "word tokens and scope lookup in n open IF": lambda n: "IF a THEN " * n,
        "word tokens in n open FOR (no IF/CASE to stop the conditional scan early)": lambda n: "FOR a DO " * n,
        "EXIT with n open IF and no loop": lambda n: "IF a THEN " * n + "EXIT;" * n,
        "closer matching nothing over n open IF": lambda n: "IF a THEN " * n + "END_FOR;" * n,
    }

    def best_of_runs(self, src: str) -> float:
        best = float("inf")
        for _ in range(self.RUNS):
            start = cpu_clock()
            lint_st(src)
            best = min(best, cpu_clock() - start)
        return best

    def test_lint_time_grows_linearly_with_the_nesting_depth(self):
        # A ratio, not an absolute bound, so a slow CI runner does not flake: both sizes slow
        # down together. Process (CPU) time, not wall time: both are single-thread CPU-bound, and it
        # drops scheduler noise. Best of three drops a run that a hiccup inflated, which would
        # otherwise push the ratio up. Rescanning the whole stack for every token is quadratic and
        # lands near 16x; per-block counts and a scope pointer land near 4x.
        for name, make in self.INPUTS.items():
            with self.subTest(name):
                t_small, t_big = self.best_of_runs(make(self.SMALL)), self.best_of_runs(make(self.BIG))
                self.assertLess(t_big, self.MAX_RATIO * max(t_small, self.TIMER_FLOOR),
                                f"depth {self.SMALL} took {t_small:.3f}s, depth {self.BIG} took {t_big:.3f}s")


class ShippedTemplates(unittest.TestCase):
    """Every template a skill hands to the model must itself pass the validator."""

    def test_all_assets_are_clean(self):
        assets = sorted((HERE.parent / "skills").glob("*/assets/*"))
        self.assertTrue(assets, "no templates found; the glob is wrong")
        for path in assets:
            with self.subTest(asset=str(path.relative_to(HERE.parent))):
                fmt, findings = plc_validate.check_file(path, None)
                self.assertIsNotNone(fmt, "template format not recognised")
                self.assertEqual([f.format(path.name) for f in findings], [])


class Xsd(unittest.TestCase):
    def test_xmllint_is_run_with_network_access_off(self):
        done = mock.Mock(stderr="x.xml validates\n")
        with mock.patch("plc_validate.shutil.which", return_value="xmllint"), \
                mock.patch("plc_validate.subprocess.run", return_value=done) as run:
            self.assertEqual(plc_validate.run_xsd(Path("x.xml"), Path("s.xsd")), [])
        self.assertIn("--nonet", run.call_args.args[0])


class CliAndHook(unittest.TestCase):
    SCRIPT = HERE.parent / "scripts" / "plc_validate.py"

    def _hook(self, path: Path) -> subprocess.CompletedProcess:
        event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}}
        return subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(event), capture_output=True, text=True)

    def test_hook_blocks_on_errors_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "p.st"
            bad.write_text("IF a THEN\n  b := 1;\n")
            r = self._hook(bad)
            self.assertEqual(r.returncode, 2)
            self.assertIn("ST002", r.stderr)
            warn = Path(d) / "w.st"
            warn.write_text("IF r = 1.5 THEN x := 1; END_IF;\n")
            r = self._hook(warn)
            self.assertEqual(r.returncode, 0)
            self.assertIn("ST020", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])
            other = Path(d) / "readme.md"
            other.write_text("IF without THEN")
            r = self._hook(other)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            csvf = Path(d) / "t.csv"
            csvf.write_text("Name\nA\nA\n")
            self.assertEqual(self._hook(csvf).returncode, 0)

    def test_hook_ignores_files_of_other_tools_that_share_a_suffix(self):
        files = {
            "jinja.xml": "{% if a %}\n<config>{{ x }}</config>\n{% endif %}\n",
            "empty.xml": "",
            "system.xml": "<System/>",
            "document.xml": '<Document><a ID="1"/><b ID="1"/></Document>',
            "movie.sub": "1\n00:00:01,000 --> 00:00:04,000\nHello\n",
            "template.st": "main(name) ::= <<\n<if(name)>if $name$ then<endif>\n>>\n",
            "script.st": "js(name) ::= <<\nfunction $name$() {\n  var x = 1;\n  if (x) { type = 2; }\n}\n>>\n",
            "empty.st": "",
            "body_on_next_line.st": "main(name) ::=\n<<\nIF <name> THEN\n>>\n",
            "args_on_two_lines.st": "main(name,\n  x) ::= <<\nIF <name> THEN\n>>\n",
            "bom.st": "\ufeffmain(name) ::= <<\nIF <name> THEN\n>>\n",
            "java_class.st": "outputFile(name,\n  members) ::=\n<<\npublic class A { x := 1; }\nCLASS B\n>>\n",
            "assign_in_template.st": "m(name, args) ::= <<\nmethod x\n  y := <args>\n  IF a THEN\n>>\n",
            "shift_jis.xml": '<?xml version="1.0" encoding="shift_jis"?><resources/>',
            "unknown_encoding.xml": '<?xml version="1.0" encoding="no-such-1"?><resources/>',
        }
        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                with self.subTest(name):
                    path = Path(d) / name
                    path.write_text(text, encoding="utf-8")
                    r = self._hook(path)
                    self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_hook_still_blocks_a_broken_plc_file_with_a_shared_suffix(self):
        plcopen = f'\n<?xml version="1.0"?>\n<project xmlns="{TC6_NS}"/>'  # text before the declaration
        files = {
            "plcopen.xml": (plcopen.encode(), "XML001"),
            "utf16.xml": (plcopen.encode("utf-16"), "XML001"),
            "simatic.xml": (b'<Document><Engineering version="V18"/><a ID="1"/><b ID="1"/></Document>', "SM004"),
            "block.sub": (b"<SubAppType/>", "FB002"),
            "prefixed.sub": (b'<p:SubAppType xmlns:p="urn:iec61499"/>', "FB002"),
            "program.st": (b"PROGRAM Main\nVAR\n Count : INT;\n", "ST002"),
            "type.st": (b"TYPE MotorState : STRUCT\n Running : BOOL;\n", "ST002"),
            "lower_program.st": (b"program Main\r\nvar\r\n Count : INT;\r\n", "ST002"),
            "lower_type.st": (b"\xef\xbb\xbftype MotorState : struct\n Running : BOOL;\n", "ST002"),
            "if.st": (b"IF a THEN\n  Start();\n", "ST002"),
            "lower.st": (b"function_block A\nif x then y(); \nend_function_block\n", "ST002"),
            "bnf_comment.st": (b"(* x ::= y *)\nIF a THEN\n b := 1;\n", "ST002"),
            "bnf_string.st": (b"IF a THEN\n s := 'x ::= <<';\n", "ST002"),
            "utf16_valid.xml": (('<?xml version="1.0" encoding="UTF-16"?><p:project xmlns:p="%s"/>' % TC6_NS).encode("utf-16"), "PX003"),
            "gb2312.xml": (('<?xml version="1.0" encoding="gb2312"?><!-- \u7535\u673a --><p:project xmlns:p="%s"/>' % TC6_NS).encode("gb2312"), "PX003"),
            "method.st": (b"METHOD Foo : BOOL\nx();\n", "ST002"),
            "case.st": (b"CASE state OF\n 1: Start();\n", "ST002"),
            "late_root.fbt": (b"<!--" + b"x" * 5000 + b"--><FBType/>", "FB002"),
            "assign.st": (b"if a then b := 1;\n", "ST002"),
        }
        with tempfile.TemporaryDirectory() as d:
            for name, (data, code) in files.items():
                with self.subTest(name):
                    path = Path(d) / name
                    path.write_bytes(data)
                    r = self._hook(path)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn(code, r.stderr)

    def test_the_cli_still_judges_a_file_the_hook_ignores(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xml"
            path.write_text("")
            r = subprocess.run([sys.executable, str(self.SCRIPT), str(path)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("XML001", r.stdout)

    def test_an_unreadable_encoding_does_not_hide_the_other_files(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.xml").write_text('<?xml version="1.0" encoding="no-such-1"?><resources/>')
            (Path(d) / "b.st").write_text("END_IF;\n")
            r = subprocess.run([sys.executable, str(self.SCRIPT), d], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (1, ""))
            self.assertIn("b.st", r.stdout)
            r = subprocess.run([sys.executable, str(self.SCRIPT), "--format", "plcopen", str(Path(d) / "a.xml")], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (1, ""))
            self.assertIn("XML001", r.stdout)

    def test_hook_ignores_a_name_no_file_can_have(self):
        for name in ("a" * 300 + ".st", "a\0.st"):
            r = self._hook(Path(tempfile.gettempdir()) / name)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_hook_ignores_an_event_it_cannot_read(self):
        events = [b"", b"x", b"\xff\xfe{", b"[]", b"null", b"5", b'"x"', b'{"tool_input": "x"}', b'{"tool_input": {"file_path": 5}}',
                  b'{"tool_input": {"file_path": ["a.st"]}}', b'{"toolCall": []}', b'{"toolCall": {"args": "x"}}',
                  b'{"cwd": 5, "tool_input": {"file_path": "no-such.st"}}', b"[" * 200000]
        for event in events:
            with self.subTest(event[:50]):
                r = subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=event, capture_output=True)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_hook_resolves_a_relative_path_against_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.st").write_text("IF a THEN\n  b := 1;\n")
            event = {"cwd": d, "tool_input": {"file_path": "p.st"}}
            r = subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(event), capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)

    def test_hook_antigravity_payload(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "p.st"
            bad.write_text("IF a THEN\n  b := 1;\n")
            event_bad = {
                "conversationId": "test-123",
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(bad)}},
            }
            r_bad = subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(event_bad), capture_output=True, text=True)
            self.assertEqual(r_bad.returncode, 2)
            self.assertIn("ST002", r_bad.stderr)

            good = Path(d) / "g.st"
            good.write_text("x := 1;\n")
            event_good = {
                "conversationId": "test-123",
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(good)}},
            }
            r_good = subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(event_good), capture_output=True, text=True)
            self.assertEqual(r_good.returncode, 0)
            self.assertEqual(r_good.stdout.strip(), "{}")

            replace_good = {
                "conversationId": "test-123",
                "toolCall": {"name": "replace_file_content", "args": {"TargetFile": str(good)}},
            }
            r_replace = subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(replace_good), capture_output=True, text=True)
            self.assertEqual(r_replace.returncode, 0)
            self.assertEqual(r_replace.stdout.strip(), "{}")

    def test_cli_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "g.st"
            good.write_text("x := 1;\n")
            r = subprocess.run([sys.executable, str(self.SCRIPT), "--json", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads(r.stdout)["checked"], 1)
            (Path(d) / "b.st").write_text("END_IF;\n")
            r = subprocess.run([sys.executable, str(self.SCRIPT), d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
