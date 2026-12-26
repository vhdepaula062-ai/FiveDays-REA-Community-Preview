using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Text.RegularExpressions;
namespace FiveDaysInternalUpdater {
static class Program {
 const string App="FiveDays Community Preview.exe";
 static string Hash(string path){using(var h=SHA256.Create())using(var f=File.OpenRead(path))return BitConverter.ToString(h.ComputeHash(f)).Replace("-","").ToLowerInvariant();}
 static bool Plain(string p){return (File.GetAttributes(p)&FileAttributes.ReparsePoint)==0;}
 static bool ValidHash(string s){return s!=null&&Regex.IsMatch(s,"^[0-9a-f]{64}$");}
 static Dictionary<string,object> Read(string p){if(!File.Exists(p)||!Plain(p))throw new IOException("invalid update metadata");return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(p));}
 static string Value(Dictionary<string,object> r,string n){object o;return r.TryGetValue(n,out o)?o as string:null;}
 static void WriteStatus(string path,bool ok,string oldSha,string newSha,string note){
    if(File.Exists(path)&&!Plain(path))throw new IOException("invalid status path");
    File.WriteAllText(path,new JavaScriptSerializer().Serialize(new {ok=ok,old_sha=oldSha,new_sha=newSha,note=note}));
 }
 public static void Apply(string app,string oldSha,string newSha,bool restart){
    if(!ValidHash(oldSha)||!ValidHash(newSha))throw new IOException("invalid hash");
    app=Path.GetFullPath(app);if(Path.GetFileName(app)!=App||!File.Exists(app)||!Plain(app))throw new IOException("invalid app");
    string root=Path.GetDirectoryName(app);for(var d=new DirectoryInfo(root);d!=null;d=d.Parent)if((d.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("invalid app directory");
    string stage=Path.Combine(root,".fivedays-update");if(!Directory.Exists(stage)||!Plain(stage))throw new IOException("invalid update directory");
    string payload=Path.Combine(stage,"payload.exe"),backup=Path.Combine(stage,"previous.bak"),older=Path.Combine(stage,"older.bak"),status=Path.Combine(stage,"status.json"),request=Path.Combine(stage,"request.json"),backupMeta=Path.Combine(stage,"backup.json");
    var owner=Read(Path.Combine(stage,"owner.json"));if(Value(owner,"application")!="FiveDaysCommunityUpdater")throw new IOException("invalid ownership marker");
    var q=Read(request);if(Value(q,"old_sha")!=oldSha||Value(q,"new_sha")!=newSha)throw new IOException("request mismatch");
    if(!File.Exists(payload)||!Plain(payload)||Hash(payload)!=newSha||Hash(app)!=oldSha)throw new IOException("hash mismatch");
    if(File.Exists(older))throw new IOException("prior backup rotation incomplete");
    bool rotated=false;
    if(File.Exists(backup)){
        var prev=Read(backupMeta);
        if(!Plain(backup)||!object.Equals(prev["ok"],true)||Value(prev,"new_sha")!=oldSha||Hash(backup)!=Value(prev,"old_sha"))throw new IOException("existing backup not recognized");
        File.Move(backup,older);rotated=true;
    }
    bool replaced=false;
    try{
        // Wait for the PyInstaller parent to release its executable, without killing any process.
        for(int i=0;i<30;i++){
            try{File.Replace(payload,app,backup);replaced=true;break;}
            catch(IOException){if(i==29)throw;Thread.Sleep(1000);}
        }
        if(!replaced||Hash(app)!=newSha||Hash(backup)!=oldSha)throw new IOException("verification failed");
        WriteStatus(backupMeta,true,oldSha,newSha,"verified backup");
        WriteStatus(status,true,oldSha,newSha,"updated");
        if(rotated&&File.Exists(older)&&Plain(older))File.Delete(older);
    }catch{
        if(replaced&&File.Exists(backup)&&Hash(backup)==oldSha){
            string failed=Path.Combine(stage,"failed-"+Guid.NewGuid().ToString("N")+".bak");
            File.Replace(backup,app,failed);
        }
        if(rotated&&File.Exists(older)&&!File.Exists(backup))File.Move(older,backup);
        WriteStatus(status,false,oldSha,newSha,"update failed; original application preserved or restored");
        throw;
    }
    if(restart)Process.Start(new ProcessStartInfo(app){WorkingDirectory=root,UseShellExecute=true});
 }
 [STAThread] static void Main(string[] args){
    if(args.Length!=4)Environment.Exit(2);
    try{
        int pid=int.Parse(args[0]);if(pid<=0)Environment.Exit(2);
        using(var old=Process.GetProcessById(pid)){if(!old.WaitForExit(120000))Environment.Exit(3);}
    }catch(ArgumentException){}catch{Environment.Exit(3);}
    try{Apply(args[1],args[2],args[3],true);Environment.Exit(0);}
    catch{Environment.Exit(4);}
 }
}
}
