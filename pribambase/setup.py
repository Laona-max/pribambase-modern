import bpy
from os import path
import sys
import webbrowser
import asyncio
from subprocess import Popen

from .addon import addon
from . import async_loop
from .i18n import rpt
import plistlib
from pathlib import Path


class SB_OT_setup(bpy.types.Operator):
    bl_idname = "pribambase.setup"
    bl_label = "Install Aseprite Extension"
    bl_description = "Open the folder with the bundled extension. Install it in Aseprite to connect with Blender"

    def execute(self, context):
        where = path.join(path.dirname(__file__), "aseprite")
        self.report({'INFO'}, rpt("Opening '{}'...").format(where))
        webbrowser.open(where)
        return {'FINISHED'}


class SB_OT_launch(bpy.types.Operator):
    bl_idname = "pribambase.launch"
    bl_label = "Launch Aseprite"
    bl_description = "Launch Aseprite for texture painting and wait for it to connect"

    wait_connect:bpy.props.BoolProperty(default=False, options={'HIDDEN'})

    @classmethod
    def poll(self, context):
        return not addon.connected


    def execute(self, context):
        exe = addon.prefs.executable or addon.prefs.executable_auto
        if not exe:
            self.report({'ERROR'}, rpt("Please specify a valid path to Aseprite in the add-on preferences (on macOS, choose Aseprite.app)."))
            return {'CANCELLED'}

        if not addon.connected:
            if addon.server_up:
                bpy.ops.pribambase.server_stop() # fixes some networking issues after disconnect

            if 'FINISHED' not in bpy.ops.pribambase.server_start():
                return {'CANCELLED'}

            if self.wait_connect:
                # If there's already an instance ready to connect, let it do so. That feels somewhat
                # out of control when using, but avoids situation when second instance of aseprite 
                # appears and doesn't connect to anything
                try:
                    wait = asyncio.wait_for(addon.server.ev_connect.wait(), timeout=0.1)
                    async_loop.run_blocking(wait, timeout=6.0)
                    return {'FINISHED'}
                except asyncio.TimeoutError:
                    pass # it's okay

        start_lua = path.join(path.dirname(__file__), "scripts", "start.lua")
        if sys.platform == "win32":
            from subprocess import DETACHED_PROCESS
            Popen([exe, "--script", start_lua], creationflags=DETACHED_PROCESS)
        elif sys.platform == 'darwin':
            bundle = Path(exe).expanduser().resolve()
            if bundle.suffix != '.app':
                bundle = next((p for p in bundle.parents if p.suffix == '.app'), None)
            if bundle is None or not (bundle / 'Contents/Info.plist').is_file():
                self.report({'ERROR'}, rpt('Choose the actual Aseprite.app application in the preferences'))
                return {'CANCELLED'}
            with (bundle / 'Contents/Info.plist').open('rb') as source:
                info = plistlib.load(source)
            if info.get('CFBundleIdentifier') != 'org.aseprite.Aseprite':
                self.report({'ERROR'}, rpt('The selected application is not Aseprite'))
                return {'CANCELLED'}
            # Launch Services reuses an existing editor instead of spawning a second one.
            Popen(['/usr/bin/open', '-a', str(bundle), '--args', '--script', start_lua])
        else:
            Popen([exe, "--script", start_lua])
        
        if self.wait_connect:
            try:
                wait = asyncio.wait_for(addon.server.ev_connect.wait(), timeout=5.0)
                async_loop.run_blocking(wait, timeout=6.0)
            except asyncio.TimeoutError:
                self.report({'ERROR'}, rpt("Aseprite is open. Choose File > Pribambase Sync in Aseprite first, then try again."))
                return {'CANCELLED'}

        return {'FINISHED'}
