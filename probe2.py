import cloud_phone_controller as mcp, tkinter as tk
app = mcp.CloudPhoneApp()
app.update_idletasks(); app.update()
print("frameless:", app._frameless)
print("wm attr  :", app.tk.call("wm","attributes",app,"-topmost"))
print("attrs dict:", app.attributes("-topmost"))
app.on_close()
