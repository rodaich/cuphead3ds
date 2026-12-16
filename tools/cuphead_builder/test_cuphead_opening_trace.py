import struct
from pathlib import Path
import tempfile
import unittest

from tools.cuphead_builder import cuphead_opening_trace as trace


class OpeningTraceScope(unittest.TestCase):
    def test_pinned_tool_architecture_cannot_alias_other_machines(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"tool.exe"
            header=bytearray(64)
            header[:2]=b"MZ"
            struct.pack_into("<I",header,60,len(header))
            for arch in (0x14c,0x8664):
                exe.write_bytes(header+b"PE\0\0"+struct.pack("<H",arch))
                self.assertEqual(trace.machine(exe),arch)
            exe.write_bytes(header+b"PE\0\0\x64\xaa")
            with self.assertRaises(ValueError):
                trace.machine(exe)

    def test_trace_activity_needs_distinct_actual_calls(self):
        data=b"\n".join((b"42 ID3D11Device::CreateVertexShader(pShaderBytecode=blob(700)) = S_OK",
                          b"43 ID3D11Device::CreatePixelShader() = S_OK",
                          b"95 ID3D11DeviceContext::VSSetShader()",
                          b"97 ID3D11DeviceContext::PSSetShader()",
                          b"99 ID3D11DeviceContext::IASetInputLayout()",
                          b"103 ID3D11DeviceContext::IASetVertexBuffers()",
                          b"104 ID3D11DeviceContext::IASetPrimitiveTopology()",
                          b"108 ID3D11DeviceContext::DrawIndexed()"))
        self.assertEqual(trace.evidence_lines(data),(True,True,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"CreatePixelShader(",b"CreatePixelShaderish(")),
                         (False,True,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"IASetInputLayout(",b"IAGetInputLayout(")),
                         (True,False,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"DrawIndexed(",b"InvocationDrawIndexed(")),
                         (True,True,False))
        with self.assertRaises(ValueError):
            trace.evidence_lines(b"")


    def opening_pair(self, vs=b"DXBC-test-vs", ps=b"DXBC-test-ps"):
        blobs={"blob_call1.bin":vs,"blob_call2.bin":ps}
        pairs={(trace.sha256(vs).hexdigest(),trace.sha256(ps).hexdigest()):2}
        def create(n,stage,addr,data):
            return (f'{n} ID3D11Device::Create{stage}Shader(this = 0x100, '
                    f'pShaderBytecode = blob("blob_call{n}.bin"), BytecodeLength = {len(data)}, '
                    f'pClassLinkage = NULL, pp{stage}Shader = &{addr}) = S_OK')
        rows=[create(1,"Vertex","0x101",vs),create(2,"Pixel","0x102",ps)]
        rows+=["3 ID3D11DeviceContext::VSSetShader(this = 0x1000, pVertexShader = 0x101, ppClassInstances = {}, NumClassInstances = 0)",
               "4 ID3D11DeviceContext::PSSetShader(this = 0x1000, pPixelShader = 0x102, ppClassInstances = NULL, NumClassInstances = 0)"]
        return rows,pairs,lambda name,size:blobs[name]

    def test_pair_requires_same_context_and_stock_bytecode(self):
        rows,pairs,blob=self.opening_pair()
        rows+=["5 ID3D11DeviceContext::Draw(this = 0x1001, VertexCount = 6, StartVertexLocation = 0)",
               "6 ID3D11DeviceContext::DrawIndexed(this = 0x1000, IndexCount = 6, StartIndexLocation = 0, BaseVertexLocation = 0)"]
        data="\n".join(rows).encode()
        self.assertEqual(trace.match_pairs(data,pairs,blob),[(6,2)])
        self.assertEqual(trace.match_pairs(data,pairs,lambda n,s: b"x"*s),[])
        self.assertEqual(trace.match_pairs(data.replace(b"NumClassInstances = 0",b"NumClassInstances = 1"),
                                           pairs,blob),[])
        self.assertEqual(trace.match_pairs(data.replace(b"pClassLinkage = NULL",b"pClassLinkage = 0x987"),
                                           pairs,blob),[])

    def test_pair_is_invalidated_by_clear_release_and_command_list(self):
        for barrier in ("ID3D11DeviceContext::ClearState(this = 0x1000)",
                        "ID3D11DeviceContext::ExecuteCommandList(this = 0x1000, pCommandList = 0x123, RestoreContextState = false)",
                        "ID3D11PixelShader::Release(this = 0x102) = 0",
                        "ID3D11DeviceContext::FinishCommandList(this = 0x1000, RestoreDeferredContextState = false, ppCommandList = &0x123) = S_OK"):
            rows,pairs,blob=self.opening_pair()
            rows+=["5 "+barrier,"6 ID3D11DeviceContext::Draw(this = 0x1000, VertexCount = 6, StartVertexLocation = 0)"]
            self.assertEqual(trace.match_pairs("\n".join(rows).encode(),pairs,blob),[],barrier)

    def test_deferred_context_not_reported_as_a_draw_candidate(self):
        rows,pairs,blob=self.opening_pair()
        rows.insert(2,"19 ID3D11Device::CreateDeferredContext(this = 0x100, ContextFlags = 0, ppDeferredContext = &0x1000) = S_OK")
        rows[2]="3"+rows[2][2:]
        rows[3]="4"+rows[3][1:]
        rows[4]="5"+rows[4][1:]
        rows.append("6 ID3D11DeviceContext::Draw(this = 0x1000, VertexCount = 6, StartVertexLocation = 0)")
        self.assertEqual(trace.match_pairs("\n".join(rows).encode(),pairs,blob),[])

    def test_malformed_rows_and_blob_mismatches_fail_closed(self):
        rows,pairs,blob=self.opening_pair()
        for data in (b"1 failure", "\n".join(rows+rows[1:2]).encode(),
                     "\n".join(rows).replace('blob_call1.bin','blob_call9.bin').encode()):
            with self.assertRaises(ValueError):
                trace.match_pairs(data,pairs,blob)
        with self.assertRaises(ValueError):
            trace.match_pairs("\n".join(rows).encode(),pairs,lambda n,size: b"")


    def test_index_uses_container_not_shader_token_hash(self):
        pairs=[(trace.sha256(f"container-{i}-vs".encode()).hexdigest(),
                trace.sha256(f"container-{i}-ps".encode()).hexdigest()) for i in range(3)]
        passes=[{stage:[{"sha256": digest, "shader_sha256":"a"*64}]
                 for stage,digest in zip(("progVertex","progFragment"),pair)}
                for pair in pairs]
        with tempfile.TemporaryDirectory() as d:
            index=Path(d)/"index.json"
            index.write_text(trace.json.dumps({"schema":"cuphead-opening-dxbc-v3","passes":passes}))
            self.assertEqual(trace.pair_index(index),dict(zip(pairs,range(3))))

    def test_creation_and_binding_coverage_do_not_imply_draw(self):
        rows,pairs,blob=self.opening_pair()
        vs,ps=next(iter(pairs))
        coverage=set()
        self.assertEqual(trace.match_pairs("\n".join(rows).encode(),pairs,blob,coverage=coverage),[])
        self.assertEqual(coverage,{("Vertex","creation",vs),("Pixel","creation",ps),
                                   ("Vertex","bind",vs),("Pixel","bind",ps)})
        coverage.clear()
        data="\n".join(rows).replace("pClassLinkage = NULL","pClassLinkage = 0x987").encode()
        self.assertEqual(trace.match_pairs(data,pairs,blob,coverage=coverage),[])
        self.assertEqual(coverage,{("Vertex","class_linkage",vs),("Pixel","class_linkage",ps)})

    def test_surface_identity_requires_same_frame_and_both_live_targets(self):
        before=b"cuphead-opening-surface-ids-v1 42 2 0000000000000abc 0000000000000def\nend\n"
        self.assertEqual(trace.read_surface_identity(before,before.replace(b"\n",b"\r\n")),(2,0xabc,0xdef))
        for changed in (before.replace(b"42",b"43"),before.replace(b"42 2",b"42 1"),
                        before.replace(b"def",b"abc"), before.replace(b"0def",b"0000"),
                        before.replace(b"end\n",b"end\nextra\n")):
            with self.assertRaises(ValueError):
                trace.read_surface_identity(before,changed)
            if not (b"43 " in changed or b"42 1 " in changed):
                with self.assertRaises(ValueError):
                    trace.read_surface_identity(changed,changed)

    def test_surface_view_only_checks_successful_exact_resource_roles(self):
        rows=b"\n".join((
            b"1 ID3D11Device::CreateShaderResourceView(this = 0x100, pResource = 0xabc, pDesc = NULL, ppSRView = &0x300) = S_OK",
            b"2 ID3D11Device::CreateRenderTargetView(this = 0x100, pResource = 0xdef, pDesc = &{Format = DXGI_FORMAT_R8G8B8A8_UNORM}, ppRTView = &0x400) = S_OK",
        ))
        self.assertEqual(trace.surface_view_evidence(rows,(0xabc,0xdef)),(True,True))
        self.assertEqual(trace.surface_view_evidence(rows,(0xdef,0xabc)),(False,False))
        self.assertEqual(trace.surface_view_evidence(rows.replace(b"S_OK",b"E_FAIL"),(0xabc,0xdef)),(False,False))
        with self.assertRaises(ValueError):
            trace.surface_view_evidence(rows+b"\n"+rows,(0xabc,0xdef))

    def test_marker_window_checks_stock_sources_and_proven_copy_destinations(self):
        rows=[]
        for role,(width,ptr) in enumerate(zip(trace.MARKER_WIDTHS,("0xabc","0xdef","0xabc","0xdef"))):
            rows.append(
                f"{10+2*role} ID3D11Device::CreateTexture2D(this = 0x100, pDesc = &{{Width = {width}, "
                f"Height = 17, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM}}, "
                f"pInitialData = NULL, ppTexture2D = &0x20{role}) = S_OK")
            rows.append(
                f"{11+2*role} ID3D11DeviceContext::CopySubresourceRegion(this = 0x99, pDstResource = 0x20{role}, "
                f"DstSubresource = 0, DstX = {1+role}, DstY = 2, DstZ = 0, pSrcResource = {ptr}, "
                "SrcSubresource = 0, pSrcBox = &{left = 0, top = 0, front = 0, right = 1, bottom = 1, back = 1})")
        data="\n".join(rows).encode()
        coverage=[]
        self.assertEqual(trace.marker_window(data,coverage=coverage),(13,15,0xabc,0xdef,0x99))
        self.assertEqual(coverage,[4,4])
        self.assertIsNone(trace.marker_window("\n".join(rows[:-1]).encode()))
        for bad in (data.replace(rows[-1].encode(),rows[-1].replace("0xdef","0x999").encode()),
                    data.replace(b"DstX = 4",b"DstX = 3"),
                    data.replace(rows[-1].encode(),rows[-1].replace("0x99","0xa9").encode())):
            with self.assertRaises(ValueError):
                trace.marker_window(bad)

    def test_plain_markers_do_not_accept_material_markers_or_stale_frame(self):
        from tools.cuphead_builder.cuphead_opening_trace_plain import locate
        def marks(widths):
            rows=[]
            for role,(width,ptr) in enumerate(zip(widths,("0xabc","0xdef","0xabc","0xdef"))):
                rows.extend([
                    f"{10+4*role} ID3D11Device::CreateTexture2D(this = 0x100, pDesc = &{{Width = {width}, "
                    "Height = 17, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM}, "
                    f"pInitialData = NULL, ppTexture2D = &0x20{role}) = S_OK",
                    f"{11+4*role} ID3D11DeviceContext::CopySubresourceRegion(this = 0x99, pDstResource = 0x20{role}, "
                    f"DstSubresource = 0, DstX = {1+role}, DstY = 2, DstZ = 0, pSrcResource = {ptr}, "
                    "SrcSubresource = 0, pSrcBox = &{left = 0, top = 0, front = 0, right = 1, bottom = 1, back = 1})"])
            return "\n".join(rows).encode()
        before=b"cuphead-opening-plain-surface-ids-v1 12 0000000000000001 0000000000000002\nend\n"
        plain=marks(trace.PLAIN_MARKER_WIDTHS)
        draw=b"\n16 ID3D11DeviceContext::Draw(this = 0x99, VertexCount = 3, StartVertexLocation = 0)"
        self.assertEqual(locate(before,before,marks(trace.MARKER_WIDTHS)+draw),("marker_window_missing",None))
        self.assertIsNone(trace.marker_window(plain))
        phase,row=locate(before,before,plain+draw)
        self.assertEqual((phase,row["draw_call"],row["native_plain_proof"]),("candidate",16,0))
        self.assertFalse(row["draw_bound"])
        self.assertEqual(locate(before,before,plain+draw+draw.replace(b"16",b"17",1)),("draw_ambiguous",None))
        self.assertEqual(locate(before,before,plain+draw.replace(b"0x99",b"0x98")),("draw_unsupported",None))
        with self.assertRaises(ValueError):
            locate(before,before.replace(b" 12 ",b" 13 "),plain+draw)

    def test_candidates_must_be_strictly_between_markers_and_same_pass(self):
        rows=[{"draw_call":call,"shader_pass":ps}
              for call,ps in [(8,2),(10,2),(12,1),(13,2),(20,2),(21,2)]]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"candidates.json"
            path.write_text(trace.json.dumps(rows))
            self.assertEqual(trace.window_candidates(path,(10,20,1,2),2),[13])
            self.assertEqual(trace.window_candidates(path,(10,20,1,2),1),[12])

    def test_opening_live_views_are_tied_to_slot_context_and_lifetime(self):
        rows=[
            "1 ID3D11Device::CreateShaderResourceView(this = 0x100, pResource = 0xabc, pDesc = NULL, ppSRView = &0x201) = S_OK",
            "2 ID3D11Device::CreateRenderTargetView(this = 0x100, pResource = 0xdef, pDesc = NULL, ppRTView = &0x202) = S_OK",
            "3 ID3D11DeviceContext::OMSetRenderTargets(this = 0x99, NumViews = 1, ppRenderTargetViews = &0x202, pDepthStencilView = NULL)",
            "4 ID3D11DeviceContext::PSSetShaderResources(this = 0x99, StartSlot = 2, NumViews = 2, ppShaderResourceViews = {NULL, 0x201})",
        ]
        draw="7 ID3D11DeviceContext::Draw(this = 0x99, VertexCount = 6, StartVertexLocation = 0)"
        w=(4,8,0xabc,0xdef,0x99)
        def check(events,n=3):
            return trace.live_opening_views("\n".join(events+[draw]).encode(),w,7,n)
        self.assertEqual(check(rows),(True,0x201,0x202))
        self.assertFalse(check(rows,n=2)[0])
        self.assertFalse(check(rows+["5 ID3D11ShaderResourceView::Release(this = 0x201) = 0"])[0])
        self.assertFalse(check(rows+["5 ID3D11DeviceContext::ClearState(this = 0x99)"])[0])
        self.assertFalse(check(rows+["5 ID3D11DeviceContext::PSSetShaderResources(this = 0x99, StartSlot = 3, NumViews = 1, ppShaderResourceViews = &NULL)"])[0])
        self.assertFalse(check(rows[:3]+[rows[3].replace("0x99","0x9a")])[0])
        self.assertTrue(check(rows+["5 ID3D11DeviceContext::PSSetShaderResources(this = 0x99, StartSlot = 4, NumViews = 1, ppShaderResourceViews = &NULL)"])[0])
        self.assertFalse(check(rows+["5 ID3D11DeviceContext::CSSetUnorderedAccessViews(this = 0x99, StartSlot = 0, NumUAVs = 1, ppUnorderedAccessViews = &0x333, pUAVInitialCounts = NULL)"])[0])

    def test_source_slot_reads_stock_fragment_manifest_not_default_slot(self):
        stage={"sha256":"same","sites":[{"texture":3,"route":{"name":"_MainTex","slot":3,"multisampled":False}}]}
        with tempfile.TemporaryDirectory() as d:
            index=Path(d)/"index.json"
            def write():
                index.write_text(trace.json.dumps({"schema":"cuphead-opening-dxbc-v3",
                    "passes":[{"progFragment":[{"shader_sha256":"same"}]}],
                    "texture_routes":[{"progFragment":[stage]}]}))
            write()
            self.assertEqual(trace.source_slot(index,0),3)
            stage["sha256"]="different"
            write()
            with self.assertRaises(ValueError):
                trace.source_slot(index,0)

    def test_exact_draw_input_layout_and_binding_lifetimes(self):
        rows=[
            '1 ID3D11Device::CreateInputLayout(this = 0x100, pInputElementDescs = &{SemanticName = "POSITION", SemanticIndex = 0, Format = DXGI_FORMAT_R32G32B32_FLOAT, InputSlot = 0, AlignedByteOffset = 0, InputSlotClass = D3D11_INPUT_PER_VERTEX_DATA, InstanceDataStepRate = 0}, NumElements = 1, pShaderBytecodeWithInputSignature = blob(100), BytecodeLength = 100, ppInputLayout = &0x201) = S_OK',
            '2 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 128, Usage = D3D11_USAGE_DYNAMIC, BindFlags = D3D11_BIND_VERTEX_BUFFER, CPUAccessFlags = D3D11_CPU_ACCESS_WRITE}, pInitialData = NULL, ppBuffer = &0x202) = S_OK',
            '3 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 32, Usage = D3D11_USAGE_DEFAULT, BindFlags = D3D11_BIND_INDEX_BUFFER, CPUAccessFlags = 0}, pInitialData = NULL, ppBuffer = &0x203) = S_OK',
            '4 ID3D11DeviceContext::IASetInputLayout(this = 0x99, pInputLayout = 0x201)',
            '5 ID3D11DeviceContext::IASetVertexBuffers(this = 0x99, StartSlot = 0, NumBuffers = 1, ppVertexBuffers = &0x202, pStrides = &12, pOffsets = &0)',
            '6 ID3D11DeviceContext::IASetIndexBuffer(this = 0x99, pIndexBuffer = 0x203, Format = DXGI_FORMAT_R16_UINT, Offset = 0)',
            '7 ID3D11DeviceContext::IASetPrimitiveTopology(this = 0x99, Topology = D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST)',
        ]
        indexed='9 ID3D11DeviceContext::DrawIndexed(this = 0x99, IndexCount = 6, StartIndexLocation = 2, BaseVertexLocation = -1)'
        def parse(sequence,draw=indexed):
            return trace.opening_draw_ia("\n".join(sequence+[draw]).encode(),9,0x99)
        result=parse(rows)
        self.assertEqual(result["index"],(0x203,3,2,0))
        self.assertEqual(result["vertex_streams"],[(0,0x202,2,12,0,128)])
        self.assertEqual(result["layout_elements"],[("POSITION",0,"DXGI_FORMAT_R32G32B32_FLOAT",0,0)])
        self.assertEqual(result["base_vertex"],-1)
        for event in ('8 ID3D11Buffer::Release(this = 0x202) = 0',
                      '8 ID3D11DeviceContext::ClearState(this = 0x99)',
                      '8 ID3D11DeviceContext::IASetInputLayout(this = 0x99, pInputLayout = NULL)'):
            self.assertIsNone(parse(rows+[event]))
        self.assertIsNone(parse(rows,indexed.replace("Location = 2","Location = 12")))
        strip=rows[:-1]+[rows[-1].replace("TRIANGLELIST","TRIANGLESTRIP")]
        self.assertEqual(parse(strip,'9 ID3D11DeviceContext::Draw(this = 0x99, VertexCount = 4, StartVertexLocation = 0)')["topology"],"triangle_strip")
