using System;using System.Drawing;using System.Windows.Forms;
namespace FiveDaysCommunitySetup {static class UIProof{[STAThread] public static int Main(string[] args){
Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
using(var w=new SetupWindow()){w.ShowInTaskbar=false;w.StartPosition=FormStartPosition.Manual;w.Location=new Point(-20000,-20000);
int result=9;var timer=new Timer();timer.Interval=400;timer.Tick+=(a,b)=>{timer.Stop();try{w.PerformLayout();w.Refresh();using(var bm=new Bitmap(w.Width,w.Height)){w.DrawToBitmap(bm,new Rectangle(0,0,bm.Width,bm.Height));bm.Save(args[0]);}result=0;}catch(Exception e){Console.WriteLine(e);result=8;}finally{w.Close();}};
w.Shown+=(a,b)=>timer.Start();Application.Run(w);Console.WriteLine("Message loop, Shown, actual controls, close: "+result);return result;
}}}}