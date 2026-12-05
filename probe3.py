import cloud_phone_controller as mcp, tkinter as tk
app = mcp.CloudPhoneApp()
app.update_idletasks(); app.update()
print("start:", app.tk.call("wm","attributes",app,"-topmost"))
app.top_sw.deselect()
print("sw get after deselect:", app.top_sw.get())
app._toggle_topmost()
app.update()
print("after toggle off:", app.tk.call("wm","attributes",app,"-topmost"), "state:", app.always_on_top)
try:
    app.attributes("-topmost", False)
except Exception as e:
    print("direct set error:", e)
app.update()
print("after direct off:", app.tk.call("wm","attributes",app,"-topmost"))
app.on_close()
