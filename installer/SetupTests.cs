using System;using System.IO;using System.Drawing;using System.Windows.Forms;
namespace FiveDaysCommunitySetup {static class SetupTests{[STAThread] public static int Main(string[] args){
 Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
 using(var w=new SetupWindow()){var h=w.Handle;using(var b=new Bitmap(w.Width,w.Height)){w.DrawToBitmap(b,new Rectangle(0,0,b.Width,b.Height));b.Save(Path.Combine(args[0],"installer-preview.png"));}Console.WriteLine("UI constructor & actual render PASS");}
 string root=Path.Combine(args[0],"fixture-install");
 string app=Program.InstallAppOnly(root,(n,msg)=>Console.WriteLine(n+" "+msg));
 if(!File.Exists(app)||Directory.Exists(Path.Combine(root,"local-models")))return 10;
 Directory.CreateDirectory(Path.Combine(root,"local-data"));File.WriteAllText(Path.Combine(root,"local-data","test.txt"),"preserve");
 if(Program.InstallAppOnly(root,(n,msg)=>{})!=app||File.ReadAllText(Path.Combine(root,"local-data","test.txt"))!="preserve")return 11;
 string used=Path.Combine(args[0],"fixture-nonempty");Directory.CreateDirectory(used);File.WriteAllText(Path.Combine(used,"keep.txt"),"keep");
 try{Program.InstallAppOnly(used,(n,msg)=>{});return 12;}catch(IOException){}
 if(File.ReadAllText(Path.Combine(used,"keep.txt"))!="keep"||File.Exists(Path.Combine(used,Program.AppName)))return 13;
 try{Program.InstallAppOnly(Path.GetPathRoot(root),(n,msg)=>{});return 14;}catch(IOException){}
 Console.WriteLine("INSTALL APP ONLY + IDEMPOTENCE + PRESERVE + REJECT NONEMPTY/ROOT PASS");return 0;
}}}