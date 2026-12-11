// Reads what `rpgdata gen` wrote. Copy the data folder to Assets/StreamingAssets/data.
// Needs the Newtonsoft Json package (com.unity.nuget.newtonsoft-json).
//
//     var monsters = RpgData.Table<RpgData.Monster>("monsters");
//     foreach (var item in RpgData.RollDrops(monsters["forest_wolf"])) Debug.Log(item);
//
// Android and WebGL keep StreamingAssets inside the build: load the files with UnityWebRequest there.
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

public static class RpgData
{
    public class Drop { public string item; public float chance; public int min = 1; public int max = 1; }

    public class Monster
    {
        public string name, region;
        public int level, xp, gold;
        public bool boss;
        public float hp, attack, defense;
        public List<Drop> drops = new();
    }

    public static Dictionary<string, T> Table<T>(string kind)
    {
        var path = Path.Combine(Application.streamingAssetsPath, "data", kind + ".json");
        return JsonConvert.DeserializeObject<Dictionary<string, T>>(File.ReadAllText(path));
    }

    /// Item ids a beaten monster leaves behind, one entry for each.
    public static List<string> RollDrops(Monster monster)
    {
        var got = new List<string>();
        foreach (var drop in monster.drops)
            if (Random.value < drop.chance)
                for (int i = Random.Range(drop.min, drop.max + 1); i > 0; i--) got.Add(drop.item);
        return got;
    }
}
